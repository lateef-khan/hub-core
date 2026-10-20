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
3. Each draft that got lines has its `supplier_group` set to the group of the run: the Notification "Draft
   Purchase Orders Ready" links to the group's drafts by that field.
"""

import frappe
from erpnext.stock.doctype.material_request.material_request import (
	make_purchase_order,
	make_purchase_orders_by_supplier,
)
from erpnext.stock.reorder_item import create_material_request
from frappe import _

from hub_erp.ordering.types.order_line import OrderLine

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


def make_draft_orders(group: str, company: str, lines: list[OrderLine]) -> tuple[list[str], list[str]]:
	"""Returns the names of the Material Requests made and of the draft Purchase Orders that got lines."""
	request = _material_request(company, lines)
	supplier_of = {line.part.item_code: line.part.supplier for line in lines}
	rows_by_supplier: dict[str, list] = {}
	for row in request.items:
		rows_by_supplier.setdefault(supplier_of[row.item_code], []).append(row)
	open_drafts = _open_drafts(company, list(rows_by_supplier))
	orders = _new_drafts(request.name, {s: r for s, r in rows_by_supplier.items() if s not in open_drafts})
	for supplier, name in open_drafts.items():
		if supplier in rows_by_supplier:
			orders.append(_add_to_draft(request.name, name, supplier, rows_by_supplier[supplier]))
	for name in orders:
		frappe.db.set_value(PURCHASE_ORDER, name, "supplier_group", group, update_modified=False)
	return [request.name], orders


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


def _add_to_draft(request: str, order: str, supplier: str, rows: list) -> str:
	draft = make_purchase_order(
		request,
		target_doc=frappe.get_doc(PURCHASE_ORDER, order),
		args={"supplier": supplier, "filtered_children": [row.name for row in rows]},
	)
	draft.save()
	return draft.name
