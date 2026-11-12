# License: MIT
"""The queue tabs of each fulfillment point: one saved list layout of Sales Order per stage the point shows, for
everyone, in the point's order.

Frappe calls them List Filters; a List Filter with no user is a layout every user sees in the list's layout menu, in
`layout_order`. A tab's filters are on the order's lines: the line's point, and the stage of that point's work
(`orders.py`). Frappe joins the lines table once for both, so both hold on one line, and the list shows each order
once. So an order with lines on two points is in each point's tabs, by the stage of that point's lines.

The stages of each point type are fixed (`stage.TYPE_STAGES`). The point chooses which show, their names and their
order (its Tabs table, `tab_rows`). Saving the point makes, renames, orders and deletes its tabs (`sync_tabs`); a
disabled or deleted point has none. A tab is the point's while its filters are exactly the ones the point makes, so a
tab that staff changed in Desk is theirs and stays as they left it.
"""

import json

import frappe

from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, POINT_FIELD
from hub_erp.shipping.orders import LINE_SHIPPED_ON_FIELD, LINE_STAGE_FIELD, SALES_ORDER, SALES_ORDER_ITEM
from hub_erp.shipping.stage import DONE_STAGES, STAGES, TYPE_STAGES
from hub_erp.shipping.types.queue_tab import QueueTab

LIST_FILTER = "List Filter"
POINT_TAB = "Fulfillment Point Tab"


def default_tab_name(point: str, stage: str) -> str:
	return f"{point}: {stage} (7 days)" if stage in DONE_STAGES else f"{point}: {stage}"


def tab_rows(point: str, fulfillment_type: str, rows) -> list[dict]:
	"""The point's Tabs table, one row per stage of its type: its own rows first, in its order, then a row with the
	default name for each stage it lacks. A row for a stage the type does not have, or a second row for a stage, goes."""
	stages = TYPE_STAGES[fulfillment_type]
	kept = {}
	for row in rows:
		stage = row.get("stage")
		if stage in stages and stage not in kept:
			kept[stage] = {"stage": stage, "tab_name": row.get("tab_name"), "show": row.get("show")}

	missing = [
		{"stage": stage, "tab_name": default_tab_name(point, stage), "show": 1}
		for stage in stages
		if stage not in kept
	]
	return [*kept.values(), *missing]


def tab_filters(point: str, stage: str) -> list[list]:
	"""The filters of the point's tab for `stage`. Shipped and Collected count their 7 days from the last Delivery Note of the point's
	lines (`orders.py`), not from `modified`, so an edit or an invoice on an old order does not bring it back."""
	filters = [
		[SALES_ORDER_ITEM, POINT_FIELD, "=", point],
		[SALES_ORDER_ITEM, LINE_STAGE_FIELD, "=", stage],
	]
	if stage in DONE_STAGES:
		filters.append([SALES_ORDER_ITEM, LINE_SHIPPED_ON_FIELD, "Timespan", "last 7 days"])

	return filters


def wanted_tabs(point: str, rows) -> list[QueueTab]:
	"""The tabs the point's rows ask for, in their order."""
	shown = [row for row in rows if row.get("show")]
	return [
		QueueTab(
			name=row.get("tab_name"),
			stage=row.get("stage"),
			filters=tab_filters(point, row.get("stage")),
			sort_field="last_shipped_on" if row.get("stage") in DONE_STAGES else "ship_queue_order",
			sort_order="desc" if row.get("stage") in DONE_STAGES else "asc",
			layout_order=order,
		)
		for order, row in enumerate(shown, 1)
	]


def own_stage(point: str, filters: str | None) -> str | None:
	"""The stage whose tab of the point has exactly these filters, or None when the layout is not the point's. Desk
	saves a fifth value (hidden) with each filter, so only the first four count."""
	try:
		rules = [list(rule[:4]) for rule in json.loads(filters or "[]")]
	except TypeError, ValueError:
		return None

	return next((stage for stage in STAGES if rules == tab_filters(point, stage)), None)


def sync_tabs(point: str, rows, enabled: bool) -> None:
	"""Makes the point's tabs what its rows ask for: makes the missing ones, renames and orders the others, and deletes
	the ones for a stage it no longer shows. A disabled point keeps none. A tab whose name another shared layout has is
	not made: that layout is one staff changed, and it stays the only tab of that name."""
	wanted = {tab.stage: tab for tab in wanted_tabs(point, rows)} if enabled else {}
	taken_names = set()
	for layout in shared_layouts():
		stage = own_stage(point, layout.filters)
		if stage is None:
			taken_names.add(layout.filter_name)
			continue

		tab = wanted.pop(stage, None)
		if tab is None:
			frappe.delete_doc(LIST_FILTER, layout.name, ignore_permissions=True)
			continue

		changes = {
			field: value
			for field, value in tab_values(tab).items()
			if field != "filters" and layout.get(field) != value
		}
		if changes:
			frappe.db.set_value(LIST_FILTER, layout.name, changes)

	for tab in wanted.values():
		if tab.name in taken_names:
			continue

		frappe.get_doc({"doctype": LIST_FILTER, "reference_doctype": SALES_ORDER, **tab_values(tab)}).insert(
			ignore_permissions=True
		)


def rename_tabs(old: str, new: str, rows, enabled: bool) -> None:
	"""A point was renamed (Fulfillment Point `after_rename`; Frappe has already moved the lines and the other links to
	`new`). The tabs of `old` filter on its name, so they are pointed at `new` first, or they would no longer be its tabs.
	A tab name that starts with "<old>: " starts with "<new>: " now, in the Tabs table and on the layout; a name staff
	chose stays. A tab that staff changed in Desk is theirs and is not touched."""
	for layout in shared_layouts():
		stage = own_stage(old, layout.filters)
		if stage is not None:
			frappe.db.set_value(LIST_FILTER, layout.name, {"filters": json.dumps(tab_filters(new, stage))})

	renamed = []
	for row in rows:
		name = renamed_tab_name(old, new, row.get("tab_name"))

		if name != row.get("tab_name"):
			frappe.db.set_value(POINT_TAB, row.name, {"tab_name": name})

		renamed.append({"stage": row.get("stage"), "tab_name": name, "show": row.get("show")})

	sync_tabs(new, renamed, enabled)


def renamed_tab_name(old: str, new: str, tab_name: str) -> str:
	prefix = f"{old}: "
	return f"{new}: {tab_name.removeprefix(prefix)}" if tab_name.startswith(prefix) else tab_name


def remove_tabs(point: str) -> None:
	"""Deletes the point's tabs: the point is gone."""
	sync_tabs(point, [], enabled=False)


def shared_layouts() -> list:
	"""The Sales Order layouts every user sees."""
	return frappe.get_all(
		LIST_FILTER,
		filters={"reference_doctype": SALES_ORDER, "for_user": ("is", "not set")},
		fields=["name", "filter_name", "filters", "sort_field", "sort_order", "layout_order"],
	)


def tab_values(tab: QueueTab) -> dict:
	return {
		"filter_name": tab.name,
		"filters": json.dumps(tab.filters),
		"sort_field": tab.sort_field,
		"sort_order": tab.sort_order,
		"layout_order": tab.layout_order,
	}


@frappe.whitelist()
def point_tab_groups() -> list[dict]:
	"""For the Sales Order list's layout menu (public/js/point_tab_menu.js): each point that has tabs, with its own tabs
	in menu order. A tab is `name`, the layout's name, and `label`, what the menu row shows inside the point's submenu: the
	tab's name without its "<point>: " start. A layout is a point's tab by its filters (`own_stage`), as in `sync_tabs`, so a
	tab that staff changed, and every other layout, stays where it is."""
	frappe.has_permission(SALES_ORDER, throw=True)

	layouts = sorted(shared_layouts(), key=lambda layout: layout.layout_order or 0)
	groups = []
	for point in frappe.get_all(
		FULFILLMENT_POINT, filters={"disabled": 0}, pluck="name", order_by="creation"
	):
		tabs = [
			{"name": layout.filter_name, "label": layout.filter_name.removeprefix(f"{point}: ")}
			for layout in layouts
			if own_stage(point, layout.filters) is not None
		]
		if tabs:
			groups.append({"point": point, "tabs": tabs})

	return groups
