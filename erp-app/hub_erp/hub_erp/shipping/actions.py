# License: MIT
"""The three bulk actions of the ship queue, in the Sales Order list's Actions menu (`public/js/sales_order_list.js`).

Each acts on works: an order's lines for one fulfillment point. From a point's tab the list sends the point, and the
action works on that point's lines of each ticked order. With no point it works on each work of the order. An order
whose lines are all on one point has one work: the whole order.

- "Print pick sheets": for each ticked work in Ready, one draft Delivery Note of its reserved stock, made with
  the ERP's own `make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse its stock is reserved in.
  It carries only the work's lines. `pick_sheet` is the one place a work's note is made: a Partner point's send is
  the same note (`partner_send.py`). Its lines are in bin order, and it is marked for the part scan check (`scan.py`)
  when the point has that step. The orders move to Picking. A ticked work already in Picking gets its pick sheet
  printed again: its one draft Delivery Note (`work_notes`), as it is. Nothing is made or written, so its stage, stock
  and reservations stay; a work with no draft note, or more than one, is skipped. The list then prints the new and the
  reprinted notes as one PDF, in queue order, in the Delivery Note's default print format, so a company changes what
  is printed there, not here. A Partner point's work is never in Picking (it is With partner), so its send is never
  reprinted here; a Pickup point's work in Picking is its pick sheet not yet packed, and it is.
- "Reserve stock": for each ticked work in Back ordered, the ERP's own Sales Order reserve, one order at a time in
  queue order (priority first, then the oldest), so the first orders get the stock first. With "Allow part
  shipments" (`settings.py`) a partly reserved work in Ready (or With partner) gets its missing lines topped up too. With "Fill whole
  orders first" an order whose missing lines the free stock cannot fully cover is skipped.

- "Hand over": for each ticked work in Ready for pickup (a Pickup point's packed pick sheet), submit its draft Delivery
  Note, which is when the stock leaves. A Pickup point's pick sheet is marked for hand-over (`HAND_OVER_FIELD`), so
  the pack flow's auto finish never submits it: only this action, or the Hand over button on the note (`hand_over_note`),
  does. The work is Collected then.

"Reserve stock" also runs by itself when stock comes in (`auto_reserve.py`), through `reserve_order`.

The ERP version 16 refuses a Pick List for an order that has reserved stock, so the pick sheet is the draft Delivery Note.
Both check the user's right on each order first, then lock the order and work out its stage again, so two people
running an action at once cannot pick or reserve one order twice. Each order runs on its own savepoint: one that
fails is rolled back and reported, and the others go on.
"""

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.ask_first.answers import asking
from hub_erp.shipping.fill import can_fill, stock_needed
from hub_erp.shipping.fulfillment_points import POINT_FIELD, point_type, scans_parts
from hub_erp.shipping.orders import (
	HAND_OVER_FIELD,
	SALES_ORDER,
	SALES_ORDER_ITEM,
	is_stock_item,
	refresh_works,
)
from hub_erp.shipping.part_ship import cap, note_lines, rest_of
from hub_erp.shipping.scan import DELIVERY_NOTE, DELIVERY_NOTE_ITEM, SCAN_FLAG
from hub_erp.shipping.settings import fill_whole_orders_first, part_shipments_allowed
from hub_erp.shipping.stage import (
	BACK_ORDERED,
	NOT_IN_QUEUE,
	PARTNER,
	PICKING,
	PICKUP,
	READY,
	READY_FOR_PICKUP,
	TOLERANCE,
	WITH_PARTNER,
	order_stage,
	queue_order,
)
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
NO_PICK_SHEET = "no open pick sheet found"
MANY_PICK_SHEETS = "more than one open pick sheet"


def skipped(name: str, stage: str, reason: str = "") -> dict:
	return {"order": name, "stage": stage or NOT_IN_QUEUE, "reason": reason}


def failed(name: str, error: Exception) -> dict:
	return {"order": name, "error": str(error)}


def locked_works(name: str, ptype: str | None, part_shipments: bool) -> dict[str, str] | None:
	"""The stage of each work of the order, worked out again under a lock on the order, or None when the user may not
	`ptype` it.
	With no `ptype` nobody is asked: the automatic reserve (`auto_reserve.py`) runs as the system.

	The commit ends the request's read snapshot, so after the lock the stage reads what another request that held
	the lock committed (a draft Delivery Note, a reservation), and the second of two requests skips the order.
	"""
	if ptype and not frappe.has_permission(SALES_ORDER, ptype, name):
		return None
	frappe.db.commit()
	frappe.db.get_value(SALES_ORDER, name, "name", for_update=True)
	return refresh_works(name, part_shipments)


def stage_of(works: dict[str, str], point: str | None) -> str:
	"""The stage of the point's work, or with no point the order's own stage."""
	return order_stage(works.values()) if point is None else works.get(point, NOT_IN_QUEUE)


def order_points(name: str) -> list[str]:
	"""The points of the order's lines, each once, in line order ("" for lines with none)."""
	points = frappe.get_all(
		SALES_ORDER_ITEM,
		filters={"parent": name, "parenttype": SALES_ORDER},
		pluck=POINT_FIELD,
		order_by="idx asc",
	)
	return list(dict.fromkeys(point or "" for point in points))


@frappe.whitelist(methods=["POST"])
def make_pick_sheets(orders, point: str | None = None, answers=None) -> dict:
	"""One draft Delivery Note per ticked work in Ready: of `point`, or of each point of the order. A work in Picking
	gets its pick sheet printed again, with nothing made or changed. Returns the notes made (`delivery_notes`), the notes
	printed again (`reprinted`), every note to print in queue order with its order (`pick_sheets`), and the orders
	skipped or failed.

	`answers` are the answers to the company's questions (`hub_erp_ask_first`, ask_first/): checked before anything is
	made, and given to the company's own code while the notes are saved (`current_answers("make_pick_sheets")`)."""
	frappe.has_permission(DELIVERY_NOTE, "create", throw=True)
	with asking("make_pick_sheets", answers):
		return _make_pick_sheets(orders, point or None)


def _make_pick_sheets(orders, point: str | None) -> dict:
	part_shipments = part_shipments_allowed()
	result = {"delivery_notes": [], "reprinted": [], "pick_sheets": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		works = locked_works(name, "read", part_shipments)
		if works is None:
			result["skipped"].append(skipped(name, NOT_IN_QUEUE, NO_PERMISSION))
			continue

		chosen = [
			work for work in ([point] if point is not None else works) if works.get(work) in (READY, PICKING)
		]
		if not chosen:
			result["skipped"].append(skipped(name, stage_of(works, point)))
			continue

		for work in chosen:
			if works[work] == PICKING:
				reprint(name, work, result)
				continue

			frappe.db.savepoint(SAVEPOINT)
			try:
				note = make_pick_sheet(name, work)
			except frappe.ValidationError as error:
				frappe.db.rollback(save_point=SAVEPOINT)
				result["failed"].append(failed(name, error))
				continue

			result["delivery_notes"].append(note)
			result["pick_sheets"].append({"order": name, "delivery_note": note, "reprint": False})

	return result


def reprint(name: str, point: str, result: dict) -> None:
	"""Adds the pick sheet of the order's work on `point`, which is in Picking, to `result` to print again. Writes
	nothing. A work with no draft note, or more than one, is skipped: which one to print is not ours to guess."""
	notes = work_notes(name, point)
	if len(notes) != 1:
		result["skipped"].append(skipped(name, PICKING, MANY_PICK_SHEETS if notes else NO_PICK_SHEET))
		return

	note = notes[0]
	if note in result["reprinted"]:
		return

	result["reprinted"].append(note)
	result["pick_sheets"].append({"order": name, "delivery_note": note, "reprint": True})


def make_pick_sheet(name: str, point: str = "") -> str:
	"""Saves the pick sheet of the order's lines on `point` (`pick_sheet`). Returns its name."""
	note = pick_sheet(name, point)
	note.insert()
	return note.name


def pick_sheet(
	name: str, point: str = "", lines: set[str] | None = None, rest: dict[str, float] | None = None
):
	"""The draft Delivery Note of a work, not saved: the reserved stock of the order's lines on `point`, its lines in bin
	order. Every work's note is made here: a pick sheet, and a Partner point's send (`partner_send.py`), which gives
	`lines`, the order lines to carry, and has no scan check.

	`rest` is what a part ship left on the work (`shipped.py`): the stock quantity of each order line. The note then
	holds exactly that: a line's reserved stock first, and what the reservation does not cover as a plain line."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	note = make_delivery_note(name, kwargs={"for_reserved_stock": 1})
	rows = frappe.get_all(
		SALES_ORDER_ITEM,
		filters={"parent": name, "parenttype": SALES_ORDER},
		fields=["name", POINT_FIELD, "stock_reserved_qty"],
	)
	work = {row.name for row in rows if (row.get(POINT_FIELD) or "") == point}
	if lines is not None:
		work &= lines

	if rest is not None:
		work &= set(rest)

	# The ERP maps a stock line with no reservation at its full quantity; a work's note carries only reserved stock,
	# but a rest keeps what it held.
	reserved = {row.name for row in rows if flt(row.stock_reserved_qty) > 0}
	note.items = [
		row
		for row in note.items
		if row.so_detail in work
		and (rest is not None or row.so_detail in reserved or not is_stock_item(row.item_code))
	]
	if rest is not None:
		note.items = cap(stock_rows(note.items), rest)
		short = rest_of(rest, note_lines(note))
		if short:
			plain = make_delivery_note(name, kwargs={"for_reserved_stock": 0})
			note.items += cap([row for row in stock_rows(plain.items) if row.so_detail in short], short)

	# The picker walks the bins in order; a line with no bin (a service) has nothing to pick, so it goes last. The sort
	# is stable, so the lines of one bin keep the order's own order.
	note.items.sort(key=lambda row: (not row.warehouse, row.warehouse or ""))
	for idx, row in enumerate(note.items, 1):
		row.idx = idx

	kind = point_type(point)
	if kind != PARTNER and scans_parts(point):
		note.set(SCAN_FLAG, 1)

	# The buyer collects a Pickup point's order: its sheet waits for Hand over, and the stock leaves then.
	if kind == PICKUP:
		note.set(HAND_OVER_FIELD, 1)

	return note


def stock_rows(rows: list) -> list:
	"""The mapped note lines with their stock quantity: a line mapped from a reservation keeps the order line's stock
	quantity until the note is saved."""
	for row in rows:
		row.stock_qty = flt(row.qty) * (flt(row.conversion_factor) or 1)

	return rows


@frappe.whitelist(methods=["POST"])
def hand_over(orders, point: str | None = None) -> dict:
	"""Submits the pick sheet of each ticked work in Ready for pickup (of `point`, or of each point of the order): the
	buyer has taken the goods, so the stock leaves now. Returns each work handed over with the stage it became (the
	submit works it out again: Collected), and the orders skipped or failed."""
	frappe.has_permission(DELIVERY_NOTE, "submit", throw=True)
	point = point or None
	part_shipments = part_shipments_allowed()
	result = {"handed_over": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		_hand_over_order(name, point, part_shipments, result)

	return result


def _hand_over_order(name: str, point: str | None, part_shipments: bool, result: dict) -> None:
	"""Hands over the order's works in Ready for pickup (of `point`, or each of its points), and adds each to `result`."""
	works = locked_works(name, "read", part_shipments)
	if works is None:
		result["skipped"].append(skipped(name, NOT_IN_QUEUE, NO_PERMISSION))
		return

	waiting = [
		work for work in ([point] if point is not None else works) if works.get(work) == READY_FOR_PICKUP
	]
	if not waiting:
		result["skipped"].append(skipped(name, stage_of(works, point)))
		return

	for work in waiting:
		frappe.db.savepoint(SAVEPOINT)
		try:
			notes = notes_to_hand_over(name, work)
			for note in notes:
				frappe.get_doc(DELIVERY_NOTE, note).submit()
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			result["failed"].append(failed(name, error))
			continue

		stage = refresh_works(name, part_shipments).get(work, NOT_IN_QUEUE)
		result["handed_over"].append({"order": name, "stage": stage, "delivery_notes": notes})


def notes_to_hand_over(name: str, point: str) -> list[str]:
	"""The draft Delivery Notes marked for hand-over that hold the order's lines on `point`."""
	notes = work_notes(name, point)
	if not notes:
		return []

	return sorted(
		frappe.get_all(
			DELIVERY_NOTE, filters={"name": ("in", notes), "docstatus": 0, HAND_OVER_FIELD: 1}, pluck="name"
		)
	)


def work_notes(name: str, point: str) -> list[str]:
	"""The draft Delivery Notes that hold the order's lines on `point`: a work's open pick sheet. The note's own
	docstatus decides, as in `orders.draft_rows`."""
	lines = {
		row.name
		for row in frappe.get_all(
			SALES_ORDER_ITEM,
			filters={"parent": name, "parenttype": SALES_ORDER},
			fields=["name", POINT_FIELD],
		)
		if (row.get(POINT_FIELD) or "") == point
	}
	rows = frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": name, "docstatus": 0, "parenttype": DELIVERY_NOTE},
		fields=["parent", "so_detail"],
	)
	notes = sorted({row.parent for row in rows if row.so_detail in lines})
	if not notes:
		return []

	return sorted(
		frappe.get_all(DELIVERY_NOTE, filters={"name": ("in", notes), "docstatus": 0}, pluck="name")
	)


@frappe.whitelist(methods=["POST"])
def hand_over_note(name: str) -> dict:
	"""The Hand over button on a pick sheet that waits for hand-over: submits that Delivery Note. The ERP's own checks
	stay the gate (a note of an unpaid order is refused, `payment_hold.py`); a refusal undoes the request."""
	frappe.has_permission(DELIVERY_NOTE, "submit", doc=name, throw=True)
	if frappe.db.get_value(DELIVERY_NOTE, {"name": name, "docstatus": 0, HAND_OVER_FIELD: 1}, "name") != name:
		frappe.throw(_("This Delivery Note is not waiting for hand-over."))

	frappe.get_doc(DELIVERY_NOTE, name).submit()
	return {"delivery_note": name}


@frappe.whitelist(methods=["POST"])
def reserve_stock(orders, point: str | None = None) -> dict:
	"""Reserves stock for each ticked work in Back ordered (of `point`, or of each point of the order), in queue order,
	and with part shipments allowed tops up each partly reserved work in Ready or With partner. Returns what each work
	became."""
	whole_orders = fill_whole_orders_first()
	part_shipments = part_shipments_allowed()
	result = {"reserved": [], "skipped": [], "failed": []}
	for name in in_queue_order(order_names(orders)):
		for work in [point] if point else order_points(name):
			outcome, entry = reserve_order(name, work, "write", whole_orders, part_shipments)
			result[outcome].append(entry)

	return result


def takes_stock(stage: str, part_shipments: bool) -> bool:
	"""True when "Reserve stock" works on a work in `stage`. With part shipments a partly reserved work is Ready, or
	With partner on a Partner point, and gets topped up."""
	return stage == BACK_ORDERED or (part_shipments and stage in (READY, WITH_PARTNER))


def reserve_order(
	name: str,
	point: str,
	ptype: str | None,
	whole_orders: bool,
	part_shipments: bool,
	wanted: set[tuple[str, str]] | None = None,
) -> tuple[str, dict]:
	"""Reserves stock for one work: the order's lines on `point`, as "Reserve stock" does. Returns "reserved",
	"skipped" or "failed", and what to tell about the order.

	`ptype` is the right the user needs on the order, or None to ask nobody. With `wanted`, a set of (item,
	warehouse), a work that needs none of them is skipped.
	"""
	works = locked_works(name, ptype, part_shipments)
	if works is None:
		return "skipped", skipped(name, NOT_IN_QUEUE, NO_PERMISSION)

	stage = works.get(point, NOT_IN_QUEUE)
	if not takes_stock(stage, part_shipments):
		return "skipped", skipped(name, stage)

	order = frappe.get_doc(SALES_ORDER, name)
	every_line = reserve_lines(order)
	lines = [line for line in every_line if line.fulfillment_point == point]
	if wanted is not None and not any(
		line.unreserved_qty > TOLERANCE and (line.item_code, line.warehouse) in wanted for line in lines
	):
		return "skipped", skipped(name, stage, NOTHING_WAITING)

	if stage != BACK_ORDERED and all(line.unreserved_qty <= TOLERANCE for line in lines):
		return "skipped", skipped(name, stage, ALL_RESERVED)

	reason = why_not_filled(lines) if whole_orders else ""
	if reason:
		return "skipped", skipped(name, stage, reason)

	frappe.db.savepoint(SAVEPOINT)
	try:
		reserve(order, lines, len(lines) == len(every_line))
	except frappe.ValidationError as error:
		frappe.db.rollback(save_point=SAVEPOINT)
		return "failed", failed(name, error)

	after = [line for line in reserve_lines(order) if line.fulfillment_point == point]
	if missing_qty(after) >= missing_qty(lines) - TOLERANCE:
		reason = CANNOT_RESERVE if stock_needed(lines) is None else NO_FREE_STOCK
		return "skipped", skipped(name, stage, reason)

	return "reserved", {"order": name, "stage": refresh_works(name, part_shipments).get(point, NOT_IN_QUEUE)}


def reserve(order, lines: list[ReserveLine], whole_order: bool) -> None:
	"""The ERP's own Sales Order reserve, for the work's `lines`. When the work is every stock line of the order it is
	the reserve of the whole order. Otherwise the ERP is given the work's lines, each
	for what it still needs; it reserves no more than is free, as it does for the whole order."""
	if whole_order:
		order.create_stock_reservation_entries(notify=False)
		return

	details = [
		{
			"sales_order_item": line.sales_order_item,
			"item_code": line.item_code,
			"warehouse": line.warehouse,
			"qty_to_reserve": line.unreserved_qty,
			"conversion_factor": 1,
		}
		for line in lines
		if line.unreserved_qty > TOLERANCE
	]
	# The ERP reads no details as "every line of the order".
	if details:
		order.create_stock_reservation_entries(items_details=details, notify=False)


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
			sales_order_item=row.name,
			fulfillment_point=row.get(POINT_FIELD) or "",
		)
		for row in order.items
		if not row.delivered_by_supplier and is_stock_item(row.item_code)
	]


def missing_qty(lines: list[ReserveLine]) -> float:
	"""The stock the order's lines still need reserved, all together."""
	return sum(max(line.unreserved_qty, 0) for line in lines)


def why_not_filled(lines: list[ReserveLine]) -> str:
	"""Why the stock free to reserve now cannot cover every line the order still needs, or "" when it can."""
	from erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry import (
		get_available_qty_to_reserve,
	)

	needed = stock_needed(lines)
	if needed is None:
		return CANNOT_RESERVE
	available = {key: flt(get_available_qty_to_reserve(*key)) for key in needed}
	return "" if can_fill(needed, available) else NOT_ENOUGH_STOCK
