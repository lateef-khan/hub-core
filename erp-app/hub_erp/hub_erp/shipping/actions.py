# License: MIT
"""The two bulk actions of the ship queue, in the Sales Order list's Actions menu (`public/js/sales_order_list.js`).

- "Print pick sheets": for each ticked order in Ready, one draft Delivery Note of its reserved stock, made with
  ERPNext's own `make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse its stock is reserved in.
  Its lines are in bin order, and it is marked for the part scan check (`scan.py`). The list then prints them all as
  one PDF, in the Delivery Note's default print format, so a company changes what is printed there, not here. The
  orders move to Picking.
- "Reserve stock": for each ticked order in Back ordered, ERPNext's own Sales Order reserve, one order at a time in
  queue order (priority first, then the oldest), so the first orders get the stock first. With "Allow part
  shipments" (`settings.py`) a partly reserved order in Ready gets its missing lines topped up too. With "Fill whole
  orders first" an order whose missing lines the free stock cannot fully cover is skipped.

"Reserve stock" also runs by itself when stock comes in (`auto_reserve.py`), through `reserve_order`.

ERPNext 16 refuses a Pick List for an order that has reserved stock, so the pick sheet is the draft Delivery Note.
Both check the user's right on each order first, then lock the order and work out its stage again, so two people
running an action at once cannot pick or reserve one order twice. Each order runs on its own savepoint: one that
fails is rolled back and reported, and the others go on.
"""

import frappe
from frappe.utils import flt

from hub_erp.shipping.fill import can_fill, stock_needed
from hub_erp.shipping.orders import SALES_ORDER, is_stock_item, refresh_order
from hub_erp.shipping.scan import DELIVERY_NOTE, SCAN_FLAG
from hub_erp.shipping.settings import fill_whole_orders_first, part_shipments_allowed
from hub_erp.shipping.short import held_by_short
from hub_erp.shipping.stage import BACK_ORDERED, NOT_IN_QUEUE, READY, TOLERANCE, queue_order
from hub_erp.shipping.types.reserve_line import ReserveLine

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
NO_PERMISSION = "no permission for this order"
NOT_ENOUGH_STOCK = "not enough free stock"
NO_FREE_STOCK = "no free stock"
CANNOT_RESERVE = "a line cannot be reserved"
ALL_RESERVED = "every line is reserved"
NOTHING_WAITING = "no line waits for this stock"


def skipped(name: str, stage: str, reason: str = "") -> dict:
	return {"order": name, "stage": stage or NOT_IN_QUEUE, "reason": reason}


def failed(name: str, error: Exception) -> dict:
	return {"order": name, "error": str(error)}


def locked_stage(name: str, ptype: str | None, part_shipments: bool) -> str | None:
	"""The order's stage worked out again under a lock on the order, or None when the user may not `ptype` it.
	With no `ptype` nobody is asked: the automatic reserve (`auto_reserve.py`) runs as the system.

	The commit ends the request's read snapshot, so after the lock the stage reads what another request that held
	the lock committed (a draft Delivery Note, a reservation), and the second of two requests skips the order.
	"""
	if ptype and not frappe.has_permission(SALES_ORDER, ptype, name):
		return None
	frappe.db.commit()
	frappe.db.get_value(SALES_ORDER, name, "name", for_update=True)
	return refresh_order(name, part_shipments)


@frappe.whitelist(methods=["POST"])
def make_pick_sheets(orders) -> dict:
	"""One draft Delivery Note per ticked order in Ready. Returns the notes made and the orders skipped or failed."""
	frappe.has_permission(DELIVERY_NOTE, "create", throw=True)
	part_shipments = part_shipments_allowed()
	result = {"delivery_notes": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		stage = locked_stage(name, "read", part_shipments)
		if stage is None:
			result["skipped"].append(skipped(name, NOT_IN_QUEUE, NO_PERMISSION))
			continue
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
	"""The order's draft Delivery Note of its reserved stock, its lines in bin order. Returns its name."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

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

	# The picker walks the bins in order; a line with no bin (a service) has nothing to pick, so it goes last. The sort
	# is stable, so the lines of one bin keep the order's own order.
	note.items.sort(key=lambda row: (not row.warehouse, row.warehouse or ""))
	for idx, row in enumerate(note.items, 1):
		row.idx = idx

	note.set(SCAN_FLAG, 1)
	note.insert()
	return note.name


@frappe.whitelist(methods=["POST"])
def reserve_stock(orders) -> dict:
	"""Reserves stock for each ticked order in Back ordered, in queue order, and with part shipments allowed tops up
	each partly reserved order in Ready. Returns what each order became."""
	whole_orders = fill_whole_orders_first()
	part_shipments = part_shipments_allowed()
	result = {"reserved": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		outcome, entry = reserve_order(name, "write", whole_orders, part_shipments)
		result[outcome].append(entry)
	return result


def reserve_order(
	name: str,
	ptype: str | None,
	whole_orders: bool,
	part_shipments: bool,
	wanted: set[tuple[str, str]] | None = None,
) -> tuple[str, dict]:
	"""Reserves stock for one order, as "Reserve stock" does. Returns "reserved", "skipped" or "failed", and what to
	tell about the order.

	`ptype` is the right the user needs on the order, or None to ask nobody. With `wanted`, a set of (item,
	warehouse), an order that needs none of them is skipped.
	"""
	stage = locked_stage(name, ptype, part_shipments)
	if stage is None:
		return "skipped", skipped(name, NOT_IN_QUEUE, NO_PERMISSION)

	if stage != BACK_ORDERED and not (stage == READY and part_shipments):
		return "skipped", skipped(name, stage)

	order = frappe.get_doc(SALES_ORDER, name)
	lines = reserve_lines(order)
	if wanted is not None and not any(
		line.unreserved_qty > TOLERANCE and (line.item_code, line.warehouse) in wanted for line in lines
	):
		return "skipped", skipped(name, stage, NOTHING_WAITING)

	if stage == READY and all(line.unreserved_qty <= TOLERANCE for line in lines):
		return "skipped", skipped(name, stage, ALL_RESERVED)

	held = held_by_short(
		{(line.item_code, line.warehouse) for line in lines if line.unreserved_qty > TOLERANCE}
	)
	reason = why_not_filled(lines, held) if whole_orders else ""
	if reason:
		return "skipped", skipped(name, stage, reason)

	frappe.db.savepoint(SAVEPOINT)
	try:
		reserve(order, lines, held)
	except frappe.ValidationError as error:
		frappe.db.rollback(save_point=SAVEPOINT)
		return "failed", failed(name, error)

	if missing_qty(reserve_lines(order)) >= missing_qty(lines) - TOLERANCE:
		reason = CANNOT_RESERVE if stock_needed(lines) is None else NO_FREE_STOCK
		return "skipped", skipped(name, stage, reason)

	return "reserved", {"order": name, "stage": refresh_order(name, part_shipments)}


def reserve_lines(order) -> list[ReserveLine]:
	"""The order's stock lines, each with the stock it still needs reserved."""
	from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
		get_sre_reserved_qty_details_for_voucher,
	)

	reserved = get_sre_reserved_qty_details_for_voucher(SALES_ORDER, order.name)
	return [
		ReserveLine(
			item_code=row.item_code,
			warehouse=row.warehouse,
			unreserved_qty=flt(row.stock_qty)
			- flt(row.delivered_qty) * (flt(row.conversion_factor) or 1)
			- flt(reserved.get(row.name, 0)),
			reservable=bool(row.reserve_stock)
			and not frappe.get_cached_value("Warehouse", row.warehouse, "is_group"),
			name=row.name,
		)
		for row in order.items
		if not row.delivered_by_supplier and is_stock_item(row.item_code)
	]


def missing_qty(lines: list[ReserveLine]) -> float:
	"""The stock the order's lines still need reserved, all together."""
	return sum(max(line.unreserved_qty, 0) for line in lines)


def reserve(order, lines: list[ReserveLine], held: dict[tuple[str, str], float]) -> None:
	"""ERPNext's own Sales Order reserve. Units `held` on a draft Short Material Issue are not on the shelf, so while an
	item and warehouse of the order has some, each line is asked for at most the free stock less them."""
	if not held:
		order.create_stock_reservation_entries(notify=False)
		return

	waiting = [line for line in lines if line.reservable and line.unreserved_qty > TOLERANCE]
	free = free_stock({(line.item_code, line.warehouse) for line in waiting}, held)
	details = []
	for line in waiting:
		key = (line.item_code, line.warehouse)
		qty = min(line.unreserved_qty, free[key])
		if qty <= TOLERANCE:
			continue

		free[key] -= qty
		details.append(
			{
				"sales_order_item": line.name,
				"warehouse": line.warehouse,
				"qty_to_reserve": qty,
				"conversion_factor": 1,
			}
		)

	if details:
		order.create_stock_reservation_entries(items_details=details, notify=False)


def free_stock(keys, held: dict[tuple[str, str], float]) -> dict[tuple[str, str], float]:
	"""The stock free to reserve now per (item, warehouse), less the units `held` on a draft Short Material Issue."""
	from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
		get_available_qty_to_reserve,
	)

	return {key: flt(get_available_qty_to_reserve(*key)) - held.get(key, 0) for key in keys}


def why_not_filled(lines: list[ReserveLine], held: dict[tuple[str, str], float]) -> str:
	"""Why the stock free to reserve now cannot cover every line the order still needs, or "" when it can."""
	needed = stock_needed(lines)
	if needed is None:
		return CANNOT_RESERVE
	return "" if can_fill(needed, free_stock(needed, held)) else NOT_ENOUGH_STOCK
