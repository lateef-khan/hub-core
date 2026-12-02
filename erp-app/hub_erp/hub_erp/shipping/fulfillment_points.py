# License: MIT
"""Which fulfillment point each line of a Sales Order goes to (docs/erp-app/fulfillment-points.md).

A fulfillment point is one kind of outbound work: Ship (we pick, pack and send), Pickup (we pick and pack, the buyer
collects) or Partner (a partner does the work with our stock and tells us when it ships). Each point has its own queue. The point is set per line, as SAP sets a
shipping point on each order item, so one order can have lines on two points. The order's `set_fulfillment_point` is
the default for its lines, as the ERP's `set_warehouse` (Set Source Warehouse) is for the lines' `warehouse`.

On each save of a Sales Order (`validate`, and `before_update_after_submit` for a line added by Update Items), a line
with no point gets one. First match wins:

1. the order's default point;
2. the proposal (`proposed_point`): the point of the order's Shipping Rule (the delivery method the buyer chose, with
   its `fulfillment_point` field), when it has one that is not disabled, else the site's default point. A site with
   none leaves the line with no point, so it is in no tab;
3. the company hook `hub_erp_fulfillment_point` may replace the proposal: functions `(sales_order, line,
   proposed_point)` that return a point name or None, in install order. The first name wins. Hub Core ships no
   function and no routing strategy.

A line that already has a point keeps it, and the hook is not asked. One exception: on a draft order, a new Shipping
Rule moves the lines that still hold the old proposal (`follow_rule_change`): they get a point again by the rules above,
as a new Set Fulfillment Point moves the lines on the form. A line a person set to another point stays. A line that
gets a new point must name one that exists and is not disabled; a line keeps its old point when the point is disabled
later.
"""

import frappe
from frappe import _

from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shipping.stage import SHIP

FULFILLMENT_POINT = "Fulfillment Point"
# The line's point, and the order's default for its lines. They have different names, as the ERP's `warehouse` and
# `set_warehouse` do: the framework's list puts a filter into the order's filter box of the same name, even a filter on a line.
POINT_FIELD = "fulfillment_point"
ORDER_POINT_FIELD = "set_fulfillment_point"
HOOK = "hub_erp_fulfillment_point"
POINT_FIELDS = ["fulfillment_type", "disabled", "scan_parts", "warehouse"]
# The point every site starts with, with the ship queue's six tabs.
SHIP_QUEUE = "Ship queue"
MADE = "hub_erp_ship_queue_point_made"


def set_points(doc, method=None) -> None:
	"""Sales Order `validate` and `before_update_after_submit`."""
	follow_rule_change(doc)

	empty = [row for row in doc.get("items") or [] if not row.get(POINT_FIELD)]
	if empty:
		functions = [] if doc.get(ORDER_POINT_FIELD) else hook_functions(HOOK)
		proposed = proposal(doc)
		for row in empty:
			row.fulfillment_point = chosen_point(functions, doc, row, proposed) or ""

	check_new_points(doc)


def follow_rule_change(doc) -> None:
	"""On a draft order whose Shipping Rule changed, the lines that hold the old proposal lose it, so they get the new
	one. A submitted order does not change."""
	before = doc.get_doc_before_save()
	if doc.docstatus != 0 or not before or before.get("shipping_rule") == doc.get("shipping_rule"):
		return

	old = proposal(before)
	if not old or old == proposal(doc):
		return

	for row in doc.get("items") or []:
		if row.get(POINT_FIELD) == old:
			row.fulfillment_point = ""


def proposal(doc) -> str | None:
	"""The point a line with no point is proposed: the order's default, else its Shipping Rule's point, else the site's
	default point."""
	return doc.get(ORDER_POINT_FIELD) or rule_point(doc) or default_point()


def rule_point(doc) -> str | None:
	"""The point of the order's Shipping Rule, or None when it has no rule, the rule names no point, or the point is
	disabled (it takes no new lines)."""
	rule = doc.get("shipping_rule")
	point = rule and frappe.db.get_value("Shipping Rule", rule, POINT_FIELD)
	values = point_values(point)
	return point if values and not values.disabled else None


def chosen_point(functions, doc, row, proposed: str | None) -> str | None:
	"""The first point a company function names for the line, or the proposal."""
	for function in functions:
		point = function(doc, row, proposed)
		if point:
			return point

	return proposed


def check_new_points(doc) -> None:
	"""Refuses a line whose point is new or changed and does not exist or is disabled."""
	before = doc.get_doc_before_save()
	old = {row.name: row.get(POINT_FIELD) for row in (before.get("items") or [])} if before else {}
	for row in doc.get("items") or []:
		point = row.get(POINT_FIELD)
		if not point or old.get(row.name) == point:
			continue

		values = point_values(point)
		if not values:
			frappe.throw(_("Fulfillment Point {0} does not exist.").format(point))

		if values.disabled:
			frappe.throw(_("Fulfillment Point {0} is disabled: it takes no new lines.").format(point))


def point_values(point: str):
	"""The point's type, disabled flag and steps, or None when there is no such point."""
	if not point:
		return None

	return frappe.db.get_value(FULFILLMENT_POINT, point, POINT_FIELDS, as_dict=True, cache=True)


def point_type(point: str) -> str:
	"""The point's type. A line with no point, or a point that is gone, is shipped by us."""
	values = point_values(point)
	return (values and values.fulfillment_type) or SHIP


def point_types(so_details) -> set[str]:
	"""The types of the points of the Sales Order Item lines `so_details`."""
	names = sorted({name for name in so_details if name})
	if not names:
		return set()

	points = frappe.get_all("Sales Order Item", filters={"name": ("in", names)}, pluck=POINT_FIELD)
	return {point_type(point) for point in set(points)}


def scans_parts(point: str) -> bool:
	"""True when the point's pick sheets have the part scan check. A line with no point has it."""
	values = point_values(point)
	return not values or bool(values.scan_parts)


def on_type_change(point: str, old_type: str | None, new_type: str) -> None:
	"""Fulfillment Point `on_update`. A point that changes type changes its stages, so the open work on it is worked out
	again: its lines would keep stages the new type has no tab for. One job per point, after the save commits."""
	if old_type is None or old_type == new_type:
		return

	frappe.enqueue(
		"hub_erp.shipping.orders.refresh_point_orders",
		point=point,
		queue="long",
		job_id=f"hub_erp_refresh_point_orders::{point}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def default_point() -> str | None:
	return frappe.db.get_value(FULFILLMENT_POINT, {"is_default": 1, "disabled": 0}, "name")


def apply_ship_queue_point() -> list[str]:
	"""From `apply.apply_shipping` on every install and migrate, after the custom fields its tabs filter on: a site with
	no point gets the default point "Ship queue", of type Ship, which makes the queue's six tabs. It is made once (the
	site default `MADE`), so a company that deletes it does not get it back. Returns what it made."""
	if frappe.db.get_default(MADE):
		return []

	made = []
	if not frappe.db.count(FULFILLMENT_POINT):
		new_point(SHIP_QUEUE, []).insert(ignore_permissions=True)
		made.append(SHIP_QUEUE)

	frappe.db.set_default(MADE, "1")
	return made


def new_point(name: str, tabs: list[dict]):
	"""A new default Ship point. With no `tabs` it shows every stage, under the default names."""
	return frappe.get_doc(
		{
			"doctype": FULFILLMENT_POINT,
			"point_name": name,
			"fulfillment_type": SHIP,
			"is_default": 1,
			"scan_parts": 1,
			"tabs": tabs,
		}
	)
