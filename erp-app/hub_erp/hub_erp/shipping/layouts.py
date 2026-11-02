# License: MIT
"""The ship queue's tabs: one saved list layout of Sales Order per stage, for everyone, each in queue order.

Frappe calls them List Filters; a List Filter with no user is a layout every user sees in the list's layout menu.
They are made once: after the first run a site default records it, so a layout that staff changed or deleted in
Desk stays as they left it.
"""

import json

import frappe

from hub_erp.shipping.orders import SALES_ORDER
from hub_erp.shipping.stage import AWAITING_PAYMENT, BACK_ORDERED, ON_HOLD, PICKING, READY, SHIPPED

LIST_FILTER = "List Filter"
MADE = "hub_erp_ship_queue_layouts_made"


def stage_is(stage: str) -> list:
	return [SALES_ORDER, "ship_stage", "=", stage]


# The name, the filters, and the sort. Shipped counts its 7 days from the last submitted Delivery Note
# (`orders.last_shipped_on`), not from `modified`, so an edit or an invoice on an old order does not bring it back.
LAYOUTS = (
	("Ship queue: Awaiting payment", [stage_is(AWAITING_PAYMENT)], "ship_queue_order", "asc"),
	("Ship queue: Ready", [stage_is(READY)], "ship_queue_order", "asc"),
	("Ship queue: Back ordered", [stage_is(BACK_ORDERED)], "ship_queue_order", "asc"),
	("Ship queue: Picking", [stage_is(PICKING)], "ship_queue_order", "asc"),
	("Ship queue: On hold", [stage_is(ON_HOLD)], "ship_queue_order", "asc"),
	(
		"Ship queue: Shipped (7 days)",
		[stage_is(SHIPPED), [SALES_ORDER, "last_shipped_on", "Timespan", "last 7 days"]],
		"last_shipped_on",
		"desc",
	),
)


def apply_layouts() -> list[str]:
	"""Runs from `apply.apply_shipping`, after the fields the layouts filter on. Returns the names it made."""
	if frappe.db.get_default(MADE):
		return []
	made = [
		name
		for name, filters, sort_field, sort_order in LAYOUTS
		if make_layout(name, filters, sort_field, sort_order)
	]
	frappe.db.set_default(MADE, "1")
	return made


def make_layout(name: str, filters: list, sort_field: str, sort_order: str) -> bool:
	"""Makes one layout for everyone unless it exists. Returns True when it made it."""
	everyone = {"reference_doctype": SALES_ORDER, "filter_name": name, "for_user": ("is", "not set")}
	if frappe.db.exists(LIST_FILTER, everyone):
		return False

	frappe.get_doc(
		{
			"doctype": LIST_FILTER,
			"reference_doctype": SALES_ORDER,
			"filter_name": name,
			"filters": json.dumps(filters),
			"sort_field": sort_field,
			"sort_order": sort_order,
		}
	).insert()
	return True
