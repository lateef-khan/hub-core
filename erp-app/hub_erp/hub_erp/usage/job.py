# License: MIT
"""The usage job: writes each stock item's daily usage from the Stock Ledger, and, in the reorder mode
"From usage", its reorder level and quantity into the Item's own Item Reorder table (`reorder.py`). In the
mode "ERPNext default" it writes the usage only and leaves every Item Reorder row as the user has it.

It runs once a day (`hooks.py`), and the "Recompute usage" button on Buying Settings runs the same
function in the background. An item with no outflow in the window gets a usage of 0 and, as ERPNext's report does, a level of its Safety Stock. After the move from the month settings (`purchasing/settings.py`), the rows stay
the same only for items whose Safety Stock is 0: a Safety Stock above 0 is added to the level (the quantity stays
the same), and an item with no usage gets level = qty = Safety Stock, so it can be ordered. Only an item whose
values change is written, and its `modified` stays as it was.

An item past its End of Life is left alone. A retiring item (Allow Purchase off) keeps its usage; in the reorder mode "From
usage" the job also deletes the Purchase row it keeps for it, since ERPNext would otherwise reorder it (see
`retiring/rule.py`).
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, nowdate

from hub_erp.retiring.rule import is_past_end_of_life
from hub_erp.usage.outflows import outflows_in_window
from hub_erp.usage.reorder import sync_reorder_rows
from hub_erp.usage.rule import FLOAT_PRECISION, item_usage, window_start
from hub_erp.usage.settings import read_usage_settings

ITEM = "Item"
JOB_ID = "hub_erp_recompute_usage"
FIELDS = ("daily_usage", "usage_from")
NOT_SET = "Buying Settings > Purchasing > Stock Warehouse is not set, so usage was not worked out."


def recompute_usage() -> int:
	"""Works out the usage of every enabled stock item. Returns how many items it wrote."""
	settings = read_usage_settings()
	if settings.stock_warehouse is None:
		frappe.logger("hub_erp").error(NOT_SET)
		return 0
	today = getdate(nowdate())
	outflows = outflows_in_window(settings, window_start(today, settings.usage_days), today)
	items = frappe.get_all(
		ITEM,
		filters={"is_stock_item": 1, "disabled": 0},
		fields=["name", "lead_time_days", "safety_stock", "is_purchase_item", "end_of_life", *FIELDS],
	)
	items = [item for item in items if not is_past_end_of_life(item.end_of_life, today)]
	retiring = {item.name for item in items if not item.is_purchase_item}
	now = now_datetime()
	usages = {
		item.name: item_usage(outflows.get(item.name), item.lead_time_days, item.safety_stock, settings)
		for item in items
	}
	written = set()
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
	if settings.reorder_from_usage:
		buying = {name: usage for name, usage in usages.items() if name not in retiring}
		written |= sync_reorder_rows(settings.stock_warehouse, buying, retiring)
	return len(written)


@frappe.whitelist()
def enqueue_recompute() -> None:
	"""The "Recompute usage" button: runs the job in the background, and tells the user when it is done."""
	frappe.has_permission("Buying Settings", "write", throw=True)
	if read_usage_settings().stock_warehouse is None:
		frappe.throw(_("Set Buying Settings > Purchasing > Stock Warehouse first."))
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


def _kept(usage) -> tuple:
	"""The part of the usage that the Item itself holds."""
	return (usage.daily_usage, usage.usage_from)


def _stored(item) -> tuple:
	"""What an item holds now, rounded as the job rounds, so equal values compare equal."""
	return (
		round(item.daily_usage or 0.0, FLOAT_PRECISION),
		getdate(item.usage_from) if item.usage_from else None,
	)
