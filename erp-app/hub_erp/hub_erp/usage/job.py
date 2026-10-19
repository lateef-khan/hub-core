# License: MIT
"""The usage job: writes each stock item's monthly usage from the Stock Ledger, and its reorder level and
quantity into the Item's own Item Reorder table (`reorder.py`).

It runs once a day (`hooks.py`), and the "Recompute usage" button on Buying Settings runs the same
function in the background. An item with no outflow in the window gets 0 and 0. Only an item whose
values change is written, and its `modified` stays as it was. An item whose reorder row is skipped is named
in an Error Log.
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, nowdate

from hub_erp.usage.outflows import outflows_in_window
from hub_erp.usage.reorder import sync_reorder_rows
from hub_erp.usage.rule import FLOAT_PRECISION, item_usage, months_before
from hub_erp.usage.settings import read_usage_settings

ITEM = "Item"
JOB_ID = "hub_erp_recompute_usage"
FIELDS = ("monthly_usage", "usage_from")


def recompute_usage() -> tuple[int, int]:
	"""Works out the usage of every enabled stock item. Returns how many items it wrote, and how many
	items' reorder rows it skipped."""
	settings = read_usage_settings()
	today = getdate(nowdate())
	outflows = outflows_in_window(settings, months_before(today, settings.usage_months), today)
	items = frappe.get_all(
		ITEM,
		filters={"is_stock_item": 1, "disabled": 0},
		fields=["name", "lead_time_days", *FIELDS],
	)
	now = now_datetime()
	usages = {item.name: item_usage(outflows.get(item.name), item.lead_time_days, settings) for item in items}
	written, skipped = set(), set()
	for item in items:
		usage = usages[item.name]
		if _stored(item) == _kept(usage):
			continue
		frappe.db.set_value(
			ITEM,
			item.name,
			{**{field: getattr(usage, field) for field in FIELDS}, "usage_updated_on": now},
			update_modified=False,
		)
		written.add(item.name)
	if settings.stock_warehouse is not None:
		rows_written, skipped = sync_reorder_rows(settings.stock_warehouse, usages)
		written |= rows_written
	if skipped:
		frappe.log_error(
			title=_("Usage job skipped {0} reorder row(s)").format(len(skipped)),
			message=_(
				"Another Item Reorder row already orders the item's shelf with request type Purchase, so the "
				"usage job did not change these items' reorder rows: {0}"
			).format(", ".join(sorted(skipped))),
		)
	return len(written), len(skipped)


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
	written, skipped = recompute_usage()
	frappe.publish_realtime(
		"msgprint",
		_("Usage recomputed. {0} item(s) changed, {1} skipped (see the Error Log).").format(written, skipped),
		user=frappe.session.user,
	)


def _kept(usage) -> tuple:
	"""The part of the usage that the Item itself holds."""
	return (usage.monthly_usage, usage.usage_from)


def _stored(item) -> tuple:
	"""What an item holds now, rounded as the job rounds, so equal values compare equal."""
	return (
		round(item.monthly_usage or 0.0, FLOAT_PRECISION),
		getdate(item.usage_from) if item.usage_from else None,
	)
