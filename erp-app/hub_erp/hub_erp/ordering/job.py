# License: MIT
"""The ordering job: on a Supplier Group's order day, the draft Purchase Orders for the parts that are due.

It runs once a day (`hooks.py`) for every Supplier Group whose `next_order_date` is today or earlier. The
"Make drafts now" button on Supplier Group runs the same function for one group in the background.

For one group (`make_group_drafts`): the parts are the enabled stock Items whose default supplier is an enabled
supplier of the group (`parts.py`). `rule.py` says which are due and how much to order. `drafts.py` makes the
Material Request and the draft Purchase Orders with the ERP's own code. Then the group's `last_order_date` is
set to today and its `next_order_date` is worked out again (`purchasing/order_cycle.py`). The save fires the
"Draft Purchase Orders Ready" Notification (`purchasing/reminder_notification.py`). A company app can leave
parts out of the drafts (`exclusions.py`). A run that ordered nothing
sets the two dates without saving the group, so no reminder says drafts are ready when none were made.

The ERP's own automatic reorder (Stock Settings `auto_indent`) orders the same parts from the same Item
Reorder rows. With it on, each part would be ordered twice, so this job refuses to run while it is on.
"""

from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from hub_erp.ordering.drafts import make_draft_orders
from hub_erp.ordering.exclusions import excluded_item_codes
from hub_erp.ordering.parts import read_parts, read_stock_levels
from hub_erp.ordering.rule import quantity_to_order
from hub_erp.ordering.types.group_drafts import GroupDrafts
from hub_erp.ordering.types.order_line import OrderLine
from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.purchasing.order_cycle import validate_supplier_group
from hub_erp.usage.settings import read_usage_settings

SUPPLIER_GROUP = "Supplier Group"
JOB_ID = "hub_erp_make_drafts"


def make_due_drafts() -> int:
	"""The daily job. Returns how many draft Purchase Orders it made or added lines to."""
	today = getdate(nowdate())
	# The framework reads an empty date as 0001-01-01 in a "<=" filter, so a group with no order cycle needs the "is set".
	groups = frappe.get_all(
		SUPPLIER_GROUP,
		filters=[["next_order_date", "is", "set"], ["next_order_date", "<=", today]],
		pluck="name",
	)
	if not groups:
		return 0
	reason = refusal()
	if reason:
		frappe.log_error(title="Draft Purchase Orders were not made", message=reason)
		return 0
	made = 0
	for group in groups:
		# One group that fails must not stop the others, and must not leave a half-made request behind.
		try:
			made += len(make_group_drafts(group, today).purchase_orders)
			frappe.db.commit()
		except Exception:  # noqa: BLE001 - the error goes to the Error Log, and the other groups still run
			frappe.db.rollback()
			frappe.log_error(title=f"Draft Purchase Orders for {group} were not made")
	return made


def refusal() -> str | None:
	"""Why the job must not run now, or None."""
	if frappe.db.get_single_value("Stock Settings", "auto_indent"):
		return _(
			"Stock Settings > Auto Material Request is on. The ERP's own reorder would order the same parts "
			"again, so no draft Purchase Orders were made. Turn it off, then run this again."
		)
	if read_usage_settings().stock_warehouse is None:
		return _(
			"Buying Settings > Purchasing > Stock Warehouse is not set, so no draft Purchase Orders were made."
		)
	return None


def make_group_drafts(group: str, today: date) -> GroupDrafts:
	"""Makes the draft Purchase Orders for a group's due parts and moves the group's cycle on."""
	reason = refusal()
	if reason:
		frappe.throw(reason)
	stock_warehouse = read_usage_settings().stock_warehouse
	levels = read_stock_levels(stock_warehouse)
	lines = []
	for part in read_parts(group, stock_warehouse):
		stock = levels.get(part.item_code, StockLevels())
		quantity = quantity_to_order(part, stock)
		if quantity > 0:
			lines.append(OrderLine(part, quantity, stock.projected))
	if lines:
		lines = _without_exclusions(group, lines)
	requests, orders, ordered = make_draft_orders(group, stock_warehouse, lines) if lines else ([], [], 0)
	_move_cycle_on(group, today, notify=bool(orders))
	return GroupDrafts(group, ordered, tuple(requests), tuple(orders))


def _without_exclusions(group: str, lines: list[OrderLine]) -> list[OrderLine]:
	"""The lines a company app does not leave out (`exclusions.py`). Its functions see the due parts once."""
	left_out = excluded_item_codes([line.part for line in lines])
	if left_out:
		frappe.logger("hub_erp").info(f"Draft Purchase Orders for {group}: left out {sorted(left_out)}.")
	return [line for line in lines if line.part.item_code not in left_out]


def _move_cycle_on(group_name: str, today: date, notify: bool) -> None:
	group = frappe.get_doc(SUPPLIER_GROUP, group_name)
	group.last_order_date = today
	if notify:
		group.save()
		return
	validate_supplier_group(group)
	frappe.db.set_value(
		SUPPLIER_GROUP,
		group_name,
		{"last_order_date": today, "next_order_date": group.next_order_date},
		update_modified=False,
	)


@frappe.whitelist()
def enqueue_make_drafts(group: str) -> None:
	"""The "Make drafts now" button: runs the job for one group in the background, and tells the user when it is done."""
	frappe.has_permission(SUPPLIER_GROUP, "write", doc=group, throw=True)
	reason = refusal()
	if reason:
		frappe.throw(reason)
	frappe.enqueue(
		"hub_erp.ordering.job.make_drafts_and_tell",
		queue="long",
		timeout=1800,
		job_id=f"{JOB_ID}_{group}",
		deduplicate=True,
		group=group,
	)


def make_drafts_and_tell(group: str) -> None:
	"""The background job runs as the user who pressed the button, so the message goes to them."""
	try:
		result = make_group_drafts(group, getdate(nowdate()))
	except Exception as error:
		frappe.db.rollback()
		frappe.publish_realtime(
			"msgprint",
			_("Draft purchase orders for {0} were not made: {1}").format(group, error),
			user=frappe.session.user,
		)
		raise
	frappe.publish_realtime(
		"msgprint",
		_("Draft purchase orders for {0}: {1} part(s) ordered, {2} draft(s) made or added to.").format(
			group, result.parts_ordered, len(result.purchase_orders)
		),
		user=frappe.session.user,
	)
