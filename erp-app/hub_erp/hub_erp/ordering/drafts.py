# License: MIT
"""Turns the due lines of a Supplier Group into draft Purchase Orders, with ERPNext's own code.

1. ERPNext's `create_material_request` (the function its own automatic reorder uses) makes one submitted
   Material Request of type Purchase for the company. It rounds the quantity up in the purchase UOM when that
   UOM cannot be split, and sets each line's Required By to today + the item's `lead_time_days`. The request
   shows in the Bins' `indented_qty` until a Purchase Order is submitted, so the next run counts it as on the way.
2. Each supplier's lines go to a draft Purchase Order. A supplier with an open draft that was not yet sent
   (no `sent_to_supplier_on`) gets the lines added to its newest one, with ERPNext's `make_purchase_order`
   (the mapping behind the Material Request's "Purchase Order" button). A sent draft is never changed. Every
   other supplier gets a new draft from ERPNext's `make_purchase_orders_by_supplier`, one per supplier.
3. A part the open draft already holds is not added as a second row: ERPNext refuses the same item twice in
   one Purchase Order ("Same item cannot be entered multiple times."). Its quantity is added to the row it has,
   in that row's UOM, and the row keeps its warehouse and Required By. Such a part is left out of the new
   Material Request. If the row came from a Material Request line, that line is raised by the same stock
   quantity (`_raise_request_line`), because the Purchase Order cannot be submitted for more than its line asks. A row
   typed by hand has no line to raise. Only a row whose warehouse is inside the stock warehouse grows: the next run
   counts no other row as on the way (`parts.py`). If the draft holds the part only outside it, the part is
   skipped for this run, and an Error Log names the part, the draft and the row's warehouse.
4. Each draft that got lines has its `supplier_group` set to the group of the run: the Notification "Draft
   Purchase Orders Ready" links to the group's drafts by that field.
"""

import frappe
from erpnext.stock.doctype.material_request.material_request import (
	make_purchase_order,
	make_purchase_orders_by_supplier,
)
from erpnext.stock.reorder_item import create_material_request
from frappe import _

from hub_erp.ordering.rule import quantity_in_uom
from hub_erp.ordering.types.order_line import OrderLine
from hub_erp.usage.types.stock_warehouse import StockWarehouse

PURCHASE_ORDER = "Purchase Order"
ITEM_FIELDS = [
	"name",
	"item_name",
	"item_group",
	"brand",
	"description",
	"stock_uom",
	"purchase_uom",
	"lead_time_days",
]


def make_draft_orders(
	group: str, stock_warehouse: StockWarehouse, lines: list[OrderLine]
) -> tuple[list[str], list[str], int]:
	"""Returns the names of the Material Requests made and of the draft Purchase Orders that got lines, and
	how many of the lines were ordered (a part skipped for a row outside the stock warehouse is not)."""
	company = stock_warehouse.company
	supplier_of = {line.part.item_code: line.part.supplier for line in lines}
	open_drafts = {
		supplier: frappe.get_doc(PURCHASE_ORDER, name)
		for supplier, name in _open_drafts(company, sorted(set(supplier_of.values()))).items()
	}
	inside = _warehouses_inside(stock_warehouse) if open_drafts else set()
	held, requested = _sort_lines(lines, open_drafts, inside, stock_warehouse.name)

	request = _material_request(company, requested) if requested else None
	rows_by_supplier: dict[str, list] = {}
	for row in request.items if request else []:
		rows_by_supplier.setdefault(supplier_of[row.item_code], []).append(row)

	orders = _new_drafts(
		request.name if request else "", {s: r for s, r in rows_by_supplier.items() if s not in open_drafts}
	)
	orders += _fill_open_drafts(open_drafts, held, request, rows_by_supplier, inside)
	for name in orders:
		frappe.db.set_value(PURCHASE_ORDER, name, "supplier_group", group, update_modified=False)
	return [request.name] if request else [], orders, len(held) + len(requested)


def _sort_lines(lines, open_drafts, inside, stock_warehouse_name) -> tuple[list, list]:
	"""The lines that grow a row the supplier's open draft holds inside the stock warehouse, and the lines to request.
	A line whose part the open draft holds only outside the stock warehouse is in neither, and is logged."""
	held, requested = [], []
	for line in lines:
		draft = open_drafts.get(line.part.supplier)
		if not draft or not _row_of(draft, line.part.item_code, None):
			requested.append(line)
		elif _row_of(draft, line.part.item_code, inside):
			held.append(line)
		else:
			_log_row_outside(draft, line.part.item_code, stock_warehouse_name)
	return held, requested


def _fill_open_drafts(open_drafts, held, request, rows_by_supplier, inside) -> list[str]:
	"""Grow the open drafts' rows by the held lines and add the request's rows of their suppliers, and save each draft
	that got lines. Returns the names of those drafts."""
	names = []
	for supplier, draft in open_drafts.items():
		added = [line for line in held if line.part.supplier == supplier]
		if not added and supplier not in rows_by_supplier:
			continue

		for line in added:
			_add_to_row(draft, line, inside)
		filled = draft
		if supplier in rows_by_supplier:
			filled = make_purchase_order(
				request.name,
				target_doc=draft,
				args={
					"supplier": supplier,
					"filtered_children": [row.name for row in rows_by_supplier[supplier]],
				},
			)
		filled.save()
		names.append(filled.name)
	return names


def _material_request(company: str, lines: list[OrderLine]):
	details = {
		item.name: item
		for item in frappe.get_all(
			"Item", filters={"name": ["in", [line.part.item_code for line in lines]]}, fields=ITEM_FIELDS
		)
	}
	items = [
		{
			"item_code": line.part.item_code,
			"warehouse": line.part.warehouse,
			"reorder_qty": line.quantity,
			"original_reorder_qty": line.part.reorder_qty,
			"projected_on_hand": line.projected,
			"reorder_level": line.part.order_point,
			"item_details": frappe._dict({**details[line.part.item_code], "item_code": line.part.item_code}),
		}
		for line in lines
	]
	made = create_material_request({"Purchase": {company: items}})
	if not made:
		# ERPNext logs the reason in the Error Log and returns nothing. The caller rolls that log back.
		reason = frappe.db.get_value(
			"Error Log", {"reference_doctype": "Material Request"}, "error", order_by="creation desc"
		)
		last_line = (reason or "").strip().splitlines()[-1:]
		frappe.throw(_("ERPNext could not make the Material Request: {0}").format("".join(last_line)))
	return made[0]


def _open_drafts(company: str, suppliers: list[str]) -> dict[str, str]:
	"""Each supplier's newest draft Purchase Order that was not sent yet."""
	drafts = frappe.get_all(
		PURCHASE_ORDER,
		filters={
			"docstatus": 0,
			"company": company,
			"supplier": ["in", suppliers],
			"is_subcontracted": 0,
			"sent_to_supplier_on": ["is", "not set"],
		},
		fields=["name", "supplier"],
		order_by="creation asc",
	)
	return {draft.supplier: draft.name for draft in drafts}


def _new_drafts(request: str, rows_by_supplier: dict[str, list]) -> list[str]:
	if not rows_by_supplier:
		return []
	return make_purchase_orders_by_supplier(
		request,
		[
			{
				"material_request_item": row.name,
				"item_code": row.item_code,
				"qty": row.qty,
				"supplier": supplier,
			}
			for supplier, rows in rows_by_supplier.items()
			for row in rows
		],
	)


def _warehouses_inside(stock_warehouse: StockWarehouse) -> set[str]:
	"""The stock warehouse and every warehouse under it, as `parts.py` counts them."""
	return set(
		frappe.get_all(
			"Warehouse",
			filters={"lft": [">=", stock_warehouse.lft], "rgt": ["<=", stock_warehouse.rgt]},
			pluck="name",
		)
	)


def _row_of(draft, item_code: str, inside: set[str] | None):
	"""The first row of the draft that holds the item, in a warehouse of `inside` (any warehouse when None)."""
	return next(
		(
			row
			for row in draft.items
			if row.item_code == item_code and (inside is None or row.warehouse in inside)
		),
		None,
	)


def _log_row_outside(draft, item_code: str, stock_warehouse: str) -> None:
	row = _row_of(draft, item_code, None)
	frappe.log_error(
		title=_("Draft Purchase Order {0} was not given {1}").format(draft.name, item_code),
		message=_(
			"The draft Purchase Order {0} holds {1} in the warehouse {2}, which is not inside the stock "
			"warehouse {3}. The ordering job does not count that row as on the way, so it did not grow it or "
			"add a second row. {1} was skipped for this run. Move the row into {3}, or send the draft."
		).format(draft.name, item_code, row.warehouse, stock_warehouse),
		reference_doctype=PURCHASE_ORDER,
		reference_name=draft.name,
	)


def _add_to_row(draft, line: OrderLine, inside: set[str]) -> None:
	"""Adds the line's quantity to the draft's row of the same item. The row keeps its UOM, warehouse and Required By."""
	row = _row_of(draft, line.part.item_code, inside)
	whole = bool(frappe.db.get_value("UOM", row.uom, "must_be_whole_number", cache=True))
	extra = quantity_in_uom(line.quantity, row.conversion_factor, whole)
	if row.material_request_item:
		_raise_request_line(row.material_request_item, extra * (row.conversion_factor or 1.0), draft.name)
	row.qty = (row.qty or 0) + extra


def _raise_request_line(line_name: str, stock_extra: float, order: str) -> None:
	"""Raises a submitted Material Request line by `stock_extra` in the stock UOM, so the Purchase Order row made from it can grow.

	ERPNext has no "Update Items" for a Material Request, so this saves the submitted request with the flag
	ERPNext sets to save a submitted document, then works out again what a save does not: the Bin's
	`indented_qty`, and the request's `per_ordered` and status. A comment on the request says what was done.
	"""
	parent = frappe.db.get_value("Material Request Item", line_name, "parent")
	request = frappe.get_doc("Material Request", parent)
	line = next(item for item in request.items if item.name == line_name)
	before = line.qty
	line.stock_qty = (line.stock_qty or 0) + stock_extra
	line.qty = line.stock_qty / (line.conversion_factor or 1.0)
	request.flags.ignore_validate_update_after_submit = True
	request.save()
	request._update_percent_field(
		{
			"target_dt": "Material Request Item",
			"target_parent_dt": request.doctype,
			"target_parent_field": "per_ordered",
			"target_ref_field": "stock_qty",
			"target_field": "ordered_qty",
			"name": request.name,
		}
	)
	request.update_requested_qty([line_name])
	request.add_comment(
		"Comment",
		_(
			"The ordering job raised the line of {0} from {1} to {2} to match the draft Purchase Order {3}."
		).format(line.item_code, before, line.qty, order),
	)
