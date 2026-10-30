# License: MIT
"""The two bulk actions of the ship queue, in the Sales Order list's Actions menu (`public/js/sales_order_list.js`).

- "Print pick sheets": for each ticked order in Ready, one draft Delivery Note of its reserved stock, made with
  ERPNext's own `make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse its stock is reserved in.
  The list then prints them all as one PDF in the "Pick Sheet" format. The orders move to Picking.
- "Reserve stock": for each ticked order in Back ordered, ERPNext's own Sales Order reserve, one order at a time in
  queue order (priority first, then the oldest), so the first orders get the stock first. With "Fill whole orders
  first" (`settings.py`) an order the free stock cannot fully cover is skipped.

ERPNext 16 refuses a Pick List for an order that has reserved stock, so the pick sheet is the draft Delivery Note.
Each order runs on its own savepoint: one that fails is rolled back and reported, and the others go on.
"""

import frappe
from frappe.utils import flt

from hub_erp.shipping.fill import can_fill, stock_needed
from hub_erp.shipping.orders import SALES_ORDER, is_stock_item, refresh_order
from hub_erp.shipping.settings import fill_whole_orders_first
from hub_erp.shipping.stage import BACK_ORDERED, NOT_IN_QUEUE, READY, queue_order
from hub_erp.shipping.types.reserve_line import ReserveLine

DELIVERY_NOTE = "Delivery Note"
SAVEPOINT = "hub_erp_ship_queue_order"


def order_names(orders) -> list[str]:
	"""The ticked order names, from the list's JSON or a list, each once."""
	if isinstance(orders, str):
		orders = frappe.parse_json(orders)
	return list(dict.fromkeys(name for name in orders or [] if name))


def in_queue_order(names: list[str]) -> list[str]:
	"""The orders as the queue lists them: priority first, then the oldest Delivery Date."""
	if not names:
		return []
	rows = frappe.get_all(
		SALES_ORDER, filters={"name": ("in", names)}, fields=["name", "ship_priority", "delivery_date"]
	)
	rows.sort(key=lambda row: queue_order(bool(row.ship_priority), row.delivery_date, row.name))
	return [row.name for row in rows]


# Why an order was skipped, besides being in another stage.
NOT_ENOUGH_STOCK = "not enough free stock"


def skipped(name: str, stage: str, reason: str = "") -> dict:
	return {"order": name, "stage": stage or NOT_IN_QUEUE, "reason": reason}


def failed(name: str, error: Exception) -> dict:
	return {"order": name, "error": str(error)}


@frappe.whitelist(methods=["POST"])
def make_pick_sheets(orders) -> dict:
	"""One draft Delivery Note per ticked order in Ready. Returns the notes made and the orders skipped or failed."""
	frappe.has_permission(DELIVERY_NOTE, "create", throw=True)
	result = {"delivery_notes": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		# The stored stage may be a moment old; the action trusts only a fresh one.
		stage = refresh_order(name)
		if stage != READY:
			result["skipped"].append(skipped(name, stage))
			continue
		frappe.db.savepoint(SAVEPOINT)
		try:
			result["delivery_notes"].append(make_pick_sheet(name))
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			result["failed"].append(failed(name, error))
	return result


def make_pick_sheet(name: str) -> str:
	"""The order's draft Delivery Note of its reserved stock. Returns its name."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	frappe.get_doc(SALES_ORDER, name).check_permission("read")
	note = make_delivery_note(name, kwargs={"for_reserved_stock": 1})
	# ERPNext maps a stock line with no reservation at its full quantity; a pick sheet carries only reserved stock.
	reserved = set(
		frappe.get_all(
			"Sales Order Item",
			filters={"parent": name, "parenttype": SALES_ORDER, "stock_reserved_qty": (">", 0)},
			pluck="name",
		)
	)
	note.items = [row for row in note.items if row.so_detail in reserved or not is_stock_item(row.item_code)]
	for idx, row in enumerate(note.items, 1):
		row.idx = idx
	note.insert()
	return note.name


@frappe.whitelist(methods=["POST"])
def reserve_stock(orders) -> dict:
	"""Reserves stock for each ticked order in Back ordered, in queue order. Returns what each order became."""
	whole_orders = fill_whole_orders_first()
	result = {"reserved": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		stage = refresh_order(name)
		if stage != BACK_ORDERED:
			result["skipped"].append(skipped(name, stage))
			continue
		order = frappe.get_doc(SALES_ORDER, name)
		if whole_orders and not can_fill_order(order):
			result["skipped"].append(skipped(name, stage, NOT_ENOUGH_STOCK))
			continue
		frappe.db.savepoint(SAVEPOINT)
		try:
			order.create_stock_reservation_entries(notify=False)
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			result["failed"].append(failed(name, error))
			continue
		result["reserved"].append({"order": name, "stage": refresh_order(name)})
	return result


def can_fill_order(order) -> bool:
	"""True when the stock free to reserve now covers every stock line the order still needs."""
	from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
		get_available_qty_to_reserve,
		get_sre_reserved_qty_details_for_voucher,
	)

	reserved = get_sre_reserved_qty_details_for_voucher(SALES_ORDER, order.name)
	lines = [
		ReserveLine(
			item_code=row.item_code,
			warehouse=row.warehouse,
			unreserved_qty=flt(row.stock_qty)
			- flt(row.delivered_qty) * (flt(row.conversion_factor) or 1)
			- flt(reserved.get(row.name, 0)),
			reservable=bool(row.reserve_stock)
			and not frappe.get_cached_value("Warehouse", row.warehouse, "is_group"),
		)
		for row in order.items
		if not row.delivered_by_supplier and is_stock_item(row.item_code)
	]
	needed = stock_needed(lines)
	available = {key: flt(get_available_qty_to_reserve(*key)) for key in needed or {}}
	return can_fill(needed, available)
