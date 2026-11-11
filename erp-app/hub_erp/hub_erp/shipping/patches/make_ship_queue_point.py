# License: MIT
"""Rebuilds the ship queue of a site that had it as the fulfillment point "Ship queue" (docs/fulfillment-points.md), so
staff see the same tabs with the same orders.

1. Makes the custom fields, which `after_migrate` would make only after the patches, because the tabs and the lines
   need them now.
2. Hands each of today's six tabs that still has the filters Hub Core made it with to the point: its filters become
   the point's (the point and the stage of the order's lines), and its name stays. A tab staff changed, renamed or
   deleted stays as they left it, and its stage shows no tab of the point, so no tab comes twice or comes back.
3. Puts every Sales Order line with no point on "Ship queue", with its order's stage and last ship date, and makes
   "Ship queue" the default of every order with none. Every order has one point, so each line's work is the whole
   order and its stage is the order's. No hooks run.
4. Makes the point, of type Ship and the default. Saving it orders its tabs in the menu.
5. Works out the stage of the open orders again.

A site that has a point already, or made "Ship queue" once, is left as it is.
"""

import json

import frappe

from hub_erp.shipping.custom_fields import apply_custom_fields
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, MADE, SHIP_QUEUE, new_point
from hub_erp.shipping.layouts import LIST_FILTER, default_tab_name, shared_layouts, tab_filters
from hub_erp.shipping.orders import SALES_ORDER, refresh_open_orders
from hub_erp.shipping.stage import SHIP, SHIPPED, TYPE_STAGES


def execute():
	if frappe.db.get_default(MADE) or frappe.db.count(FULFILLMENT_POINT):
		frappe.db.set_default(MADE, "1")
		return

	apply_custom_fields()
	taken = old_tabs(shared_layouts())
	for stage, name in taken.items():
		layout = frappe.get_doc(LIST_FILTER, name)
		layout.filters = json.dumps(tab_filters(SHIP_QUEUE, stage))
		layout.save(ignore_permissions=True)

	put_lines_on_ship_queue()
	new_point(SHIP_QUEUE, point_rows(taken)).insert(ignore_permissions=True)
	frappe.db.set_default(MADE, "1")
	refresh_open_orders()


def first_filters(stage: str) -> list[list]:
	"""The filters Hub Core made today's tab of `stage` with."""
	filters = [[SALES_ORDER, "ship_stage", "=", stage]]
	if stage == SHIPPED:
		filters.append([SALES_ORDER, "last_shipped_on", "Timespan", "last 7 days"])

	return filters


def old_tabs(layouts) -> dict[str, str]:
	"""Today's tabs that still have their name and first filters: the List Filter of each stage."""
	taken = {}
	for layout in layouts:
		try:
			rules = [list(rule[:4]) for rule in json.loads(layout.filters or "[]")]
		except TypeError, ValueError:
			continue

		for stage in TYPE_STAGES[SHIP]:
			if stage not in taken and (layout.filter_name, rules) == (
				default_tab_name(SHIP_QUEUE, stage),
				first_filters(stage),
			):
				taken[stage] = layout.name

	return taken


def point_rows(taken: dict[str, str]) -> list[dict]:
	"""The point's Tabs table: every Ship stage under today's name, shown only where it took today's tab."""
	return [
		{"stage": stage, "tab_name": default_tab_name(SHIP_QUEUE, stage), "show": int(stage in taken)}
		for stage in TYPE_STAGES[SHIP]
	]


def put_lines_on_ship_queue() -> None:
	frappe.db.sql(
		"""
		update `tabSales Order Item` line
		join `tabSales Order` sales_order on sales_order.name = line.parent
		set line.fulfillment_point = %(point)s,
			line.fulfillment_stage = sales_order.ship_stage,
			line.fulfillment_shipped_on = sales_order.last_shipped_on
		where line.parenttype = 'Sales Order' and ifnull(line.fulfillment_point, '') = ''
		""",
		{"point": SHIP_QUEUE},
	)
	frappe.db.sql(
		"update `tabSales Order` set set_fulfillment_point = %(point)s where ifnull(set_fulfillment_point, '') = ''",
		{"point": SHIP_QUEUE},
	)
