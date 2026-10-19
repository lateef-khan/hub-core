# License: MIT
"""The usage job: writes each stock item's monthly usage and order point from the Stock Ledger.

It runs once a day (`hooks.py`), and the "Recompute usage" button on Buying Settings runs the same
function in the background. An item with no outflow in the window gets 0 and 0. Only an item whose
values change is written, and its `modified` stays as it was.
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, nowdate

from hub_erp.usage.outflows import outflows_in_window
from hub_erp.usage.rule import FLOAT_PRECISION, item_usage, months_before
from hub_erp.usage.settings import read_usage_settings
from hub_erp.usage.types.item_usage import ItemUsage

ITEM = "Item"
JOB_ID = "hub_erp_recompute_usage"
FIELDS = ("monthly_usage", "order_point", "usage_from")


def recompute_usage() -> int:
	"""Works out the usage of every enabled stock item. Returns how many items it wrote."""
	settings = read_usage_settings()
	today = getdate(nowdate())
	outflows = outflows_in_window(settings, months_before(today, settings.usage_months), today)
	items = frappe.get_all(
		ITEM,
		filters={"is_stock_item": 1, "disabled": 0},
		fields=["name", "lead_time_days", *FIELDS],
	)
	now = now_datetime()
	written = 0
	for item in items:
		usage = item_usage(outflows.get(item.name), item.lead_time_days, settings)
		if _stored(item) == usage:
			continue
		frappe.db.set_value(
			ITEM,
			item.name,
			{**{field: getattr(usage, field) for field in FIELDS}, "usage_updated_on": now},
			update_modified=False,
		)
		written += 1
	return written


@frappe.whitelist()
def enqueue_recompute() -> None:
	"""The "Recompute usage" button: runs the job in the background, and tells the user when it is done."""
	frappe.has_permission("Buying Settings", "write", throw=True)
	frappe.enqueue(
		"hub_erp.usage.job.recompute_and_tell",
		queue="long",
		timeout=1800,
		job_id=JOB_ID,
		deduplicate=True,
	)


def recompute_and_tell() -> None:
	"""The background job runs as the user who pressed the button, so the message goes to them."""
	written = recompute_usage()
	frappe.publish_realtime(
		"msgprint",
		_("Usage recomputed. {0} item(s) changed.").format(written),
		user=frappe.session.user,
	)


def _stored(item) -> ItemUsage:
	"""The usage an item holds now, as the job would work it out, so equal values compare equal."""
	return ItemUsage(
		monthly_usage=round(item.monthly_usage or 0.0, FLOAT_PRECISION),
		order_point=round(item.order_point or 0.0, FLOAT_PRECISION),
		usage_from=getdate(item.usage_from) if item.usage_from else None,
	)
