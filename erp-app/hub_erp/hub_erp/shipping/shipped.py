# License: MIT
"""The shipped step: the way back in (docs/fulfillment-points.md, "Shipped: the way back in").

A partner, a label program or a file says "these lines of this order shipped". The caller maps its message onto one
`Shipment` shape (`types/shipment.py`) and calls `ship`, which does the ERPNext work once for every caller, as the
partner send (`partner_send.py`) is the one way out:

1. Replay: a submitted Delivery Note of the order with this tracking number is the answer, and nothing changes.
2. The order must ship: submitted, not On Hold or Closed, not fully delivered, and every line on it with that much
   left to deliver. Otherwise `ShipRefused`, with a code.
3. The note: the draft Delivery Note that holds the lines (by the partner send's reference, or the order's one draft
   that holds them: a partner send or a pick sheet), or a new one made by ERPNext's own `make_delivery_note`, reserved
   stock only when stock reservation is on. An item the order has on several lines ships first from the lines that
   note holds.
4. The tracking number goes on through the Scan Tracking box's own write (`scan.write_tracking`), and the Transporter
   when the carrier text names one.
5. The note's lines are lowered to what shipped, and it is submitted, so ERPNext's stock posting, the ship stage and a
   site's tracking email follow, as for the pack flow. The rest stays on a draft: a partner send's own
   `make_backorder` keeps it under the same reference; a pick sheet's rest is a new pick sheet, made as every work's
   note is (`actions.pick_sheet`). `part_ship.py` holds the part-ship rule both use.
6. One ERPNext Shipment from the note, by ERPNext's own `make_shipment`: carrier, service, AWB, pickup date, amount and
   the parcel's weight. A draft: ERPNext submits a Shipment to book it with a carrier, and this one is booked already.

It is one savepoint: a refusal or any error leaves nothing written. It runs as the user who calls it: ERPNext checks
that the user may make and submit the Delivery Note and make the Shipment (a background job runs as Administrator).
"""

import frappe
from frappe import _
from frappe.utils import nowdate

from hub_erp.shared.company_hooks import hook_settings
from hub_erp.shipping.actions import pick_sheet
from hub_erp.shipping.fulfillment_points import POINT_FIELD
from hub_erp.shipping.orders import DELIVERY_NOTE, DELIVERY_NOTE_ITEM, SALES_ORDER, order_lines
from hub_erp.shipping.part_ship import cap, note_lines, number, rest_of
from hub_erp.shipping.partner_send import BACKORDER_FIELD, NOTE_POINT_FIELD
from hub_erp.shipping.scan import TRANSPORTER_FIELDS, write_tracking
from hub_erp.shipping.stage import TOLERANCE
from hub_erp.shipping.types.ship_refused import ShipRefused
from hub_erp.shipping.types.shipment import Shipment

SAVEPOINT = "hub_erp_shipped"
# A company's carrier texts, each with its Transporter (a Supplier): `{"UPS": "United Parcel Service"}`.
CARRIER_HOOK = "hub_erp_carrier_transporters"
SUPPLIER = "Supplier"
STOCK_SETTINGS = "Stock Settings"
RESERVATION_FIELD = "enable_stock_reservation"
# The international pound. ERPNext's Shipment Parcel weight is in kg.
KG_PER_LB = 0.45359237
# ERPNext's Sales Order statuses that do not ship: the Delivery Note's own check refuses them too.
NOT_SHIPPING = {"On Hold": ShipRefused.ON_HOLD, "Closed": ShipRefused.CLOSED}


def ship(shipment: Shipment) -> str:
	"""Records that the shipment's lines shipped. Returns the submitted Delivery Note's name. Raises `ShipRefused`
	when the order or its lines do not ship; ERPNext's own refusal (a part not scanned) raises as ERPNext raises it."""
	frappe.db.savepoint(SAVEPOINT)
	try:
		return _ship(shipment)
	except Exception:
		frappe.db.rollback(save_point=SAVEPOINT)
		raise


def _ship(shipment: Shipment) -> str:
	order = order_of(shipment)
	done = replayed(order.name, shipment.tracking_number)
	if done:
		return done

	check_order(order)
	drafts = draft_notes(order.name, shipment.reference)
	lines = order_lines(order.name)
	shipped = shipped_lines(order.name, shipment, lines, drafts)
	name = open_note(order.name, shipment.reference, shipped, drafts)

	write_tracking(DELIVERY_NOTE, name, shipment.tracking_number)
	note = frappe.get_doc(DELIVERY_NOTE, name)
	held = note_lines(note)
	shipped = shipped or held
	if any(qty > held.get(line, 0) + TOLERANCE for line, qty in shipped.items()):
		refuse(ShipRefused.MORE_THAN_LEFT, _("{0} holds less than shipped.").format(name))

	note.set("items", cap(note.get("items"), shipped))
	transporter = transporter_of(shipment.carrier)
	if transporter:
		note.set(TRANSPORTER_FIELDS[DELIVERY_NOTE], transporter)

	note.submit()

	# A partner send's rest is made by its own `make_backorder` (Delivery Note `on_submit`), under its reference.
	rest = rest_of(held, shipped)
	if rest and not note.get(NOTE_POINT_FIELD):
		keep_rest(order.name, note, rest, lines)

	make_shipment_record(note, shipment)
	return name


def refuse(code: str, message: str):
	raise ShipRefused(code, message)


def order_of(shipment: Shipment):
	"""The Sales Order: the shipment's, or the one its reference's note is of. Both must agree."""
	name = shipment.sales_order
	if shipment.reference:
		of_reference = frappe.get_all(
			DELIVERY_NOTE_ITEM,
			filters={"parent": shipment.reference, "parenttype": DELIVERY_NOTE},
			pluck="against_sales_order",
		)
		if not of_reference or (name and of_reference[0] != name):
			refuse(
				ShipRefused.NOT_FOUND,
				_("{0} is no Delivery Note of {1}.").format(shipment.reference, name or _("an order")),
			)

		name = of_reference[0]

	order = frappe.db.get_value(
		SALES_ORDER, name, ["name", "docstatus", "status", "per_delivered"], as_dict=True
	)
	if not order:
		refuse(ShipRefused.NOT_FOUND, _("Sales Order {0} is not found.").format(name))

	return order


def replayed(order: str, tracking: str) -> str | None:
	"""The submitted note of the order that already has this tracking number."""
	notes = frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": order, "parenttype": DELIVERY_NOTE},
		pluck="parent",
	)
	if not notes:
		return None

	found = frappe.get_all(
		DELIVERY_NOTE,
		filters={"name": ("in", sorted(set(notes))), "docstatus": 1, "lr_no": tracking},
		pluck="name",
	)
	return found[0] if found else None


def check_order(order) -> None:
	if order.docstatus != 1:
		refuse(ShipRefused.NOT_SUBMITTED, _("Sales Order {0} is not submitted.").format(order.name))

	if order.status in NOT_SHIPPING:
		refuse(NOT_SHIPPING[order.status], _("Sales Order {0} is {1}.").format(order.name, _(order.status)))

	if number(order.per_delivered) >= 100 - TOLERANCE:
		refuse(ShipRefused.FULLY_SHIPPED, _("Sales Order {0} is fully delivered.").format(order.name))


def left(row) -> float:
	"""What is left to deliver on the order line, in its unit. A drop shipped line is the supplier's to deliver."""
	if row.delivered_by_supplier:
		return 0

	return number(row.qty) - number(row.delivered_qty)


def shipped_lines(order: str, shipment: Shipment, lines: list, drafts: list) -> dict[str, float]:
	"""The stock quantity shipped of each order line. An item with no order line ships from its lines with something
	left: first the lines an open draft note holds, then the others, each in the order's order. Empty when the shipment
	names no line: everything on the note."""
	held = set().union(*(note.so_details for note in drafts))
	lines = sorted(lines, key=lambda row: row.name not in held)

	taken: dict[str, float] = {}
	for line in shipment.lines:
		rows = [
			row
			for row in lines
			if line.so_detail in (None, row.name) and line.item_code in (None, row.item_code)
		]
		if not rows:
			refuse(
				ShipRefused.NOT_ON_ORDER,
				_("{0} is not on Sales Order {1}.").format(line.so_detail or line.item_code, order),
			)

		qty = line.qty
		for row in rows:
			take = min(qty, left(row) - taken.get(row.name, 0))
			if take > TOLERANCE:
				taken[row.name] = taken.get(row.name, 0) + take
				qty -= take

		if qty > TOLERANCE:
			refuse(
				ShipRefused.MORE_THAN_LEFT,
				_("{0} ships more than is left to deliver.").format(line.so_detail or line.item_code),
			)

	factors = {row.name: number(row.conversion_factor) or 1 for row in lines}
	return {name: qty * factors[name] for name, qty in taken.items()}


def open_note(order: str, reference: str | None, shipped: dict[str, float], drafts: list) -> str:
	"""The draft note of `drafts` that holds the shipped lines (all of a reference's, or the order's one draft, when no
	line is named), or a new one."""
	holding = [note for note in drafts if note.so_details & set(shipped)] if shipped else drafts
	if len(holding) > 1 or (holding and not set(shipped) <= holding[0].so_details):
		refuse(
			ShipRefused.SEVERAL_NOTES,
			_("The lines are not all on one open Delivery Note: send one shipment for each note."),
		)

	if holding:
		return holding[0].name

	if reference:
		refuse(ShipRefused.NO_OPEN_NOTE, _("{0} has no open Delivery Note left.").format(reference))

	note = new_note(order, shipped)
	note.insert()
	return note.name


def draft_notes(order: str, reference: str | None) -> list:
	"""The order's draft Delivery Notes, oldest first, each with `so_details`: the order lines it holds. With a
	reference, only its notes: the note of that name, and the rest of a part ship under it."""
	held: dict[str, set] = {}
	for row in frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": order, "parenttype": DELIVERY_NOTE},
		fields=["parent", "so_detail"],
	):
		held.setdefault(row.parent, set()).add(row.so_detail)

	if not held:
		return []

	# Frappe's discard sets only the note's own docstatus, so a discarded note's lines still read as drafts.
	notes = frappe.get_all(
		DELIVERY_NOTE,
		filters={"name": ("in", sorted(held)), "docstatus": 0},
		fields=["name", BACKORDER_FIELD],
		order_by="creation asc",
	)
	if reference:
		notes = [note for note in notes if reference in (note.name, note.get(BACKORDER_FIELD))]

	for note in notes:
		note["so_details"] = held[note.name]

	return notes


def new_note(order: str, lines: dict[str, float]):
	"""ERPNext's own draft Delivery Note of what is left to deliver on the order, not saved, holding only `lines` (all
	it maps when empty): reserved stock only when stock reservation is on. Not a pick sheet (`actions.pick_sheet`):
	it may hold the lines of several points, and with reservation off it holds stock that is not reserved."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	reserved = frappe.db.get_single_value(STOCK_SETTINGS, RESERVATION_FIELD)
	note = make_delivery_note(order, kwargs={"for_reserved_stock": 1 if reserved else 0})
	# A line mapped from a reservation keeps the order line's stock quantity until the note is saved.
	for row in note.get("items"):
		row.stock_qty = number(row.qty) * (number(row.conversion_factor) or 1)

	if not lines:
		return note

	mapped = note_lines(note)
	short = [line for line, qty in lines.items() if qty > mapped.get(line, 0) + TOLERANCE]
	if short:
		refuse(
			ShipRefused.MORE_THAN_LEFT,
			_("{0} ships more than is reserved or left to deliver.").format(", ".join(sorted(short))),
		)

	note.set("items", cap(note.get("items"), lines))
	return note


def keep_rest(order: str, note, rest: dict[str, float], lines: list) -> None:
	"""The rest of a part ship of a note that is no partner send: a new pick sheet of each work the rest is on, made as
	every work's note is (`actions.pick_sheet`). It holds no more than the rest, as a partner send's does
	(`partner_send.make_backorder`)."""
	points = {row.get(POINT_FIELD) or "" for row in lines if row.name in rest}
	kept = []
	for point in sorted(points):
		backorder = pick_sheet(order, point, set(rest))
		backorder.set("items", cap(backorder.get("items"), rest))
		if backorder.get("items"):
			backorder.insert()
			kept.append(backorder.name)

	if kept:
		note.add_comment("Info", _("Shipped part: the rest is in {0}.").format(", ".join(kept)))


def transporter_of(carrier: str | None) -> str | None:
	"""The Transporter the carrier text names: the company's own mapping (`hub_erp_carrier_transporters`), else a
	Supplier marked Transporter of that name or Supplier Name, without regard to case. None when it names none."""
	if not carrier:
		return None

	mapped = {text.casefold(): supplier for text, supplier in hook_settings(CARRIER_HOOK).items()}
	if carrier.casefold() in mapped:
		return mapped[carrier.casefold()]

	return frappe.db.get_value(
		SUPPLIER, {"is_transporter": 1, "name": carrier}, "name"
	) or frappe.db.get_value(SUPPLIER, {"is_transporter": 1, "supplier_name": carrier}, "name")


def make_shipment_record(note, shipment: Shipment) -> str:
	"""ERPNext's Shipment of the submitted note, by its own `make_shipment`, with what the shape says. A draft that may
	lack an address or a parcel, so a company setup gap never stops a ship."""
	from erpnext.stock.doctype.delivery_note.delivery_note import make_shipment

	record = make_shipment(note.name)
	record.carrier = shipment.carrier
	record.carrier_service = shipment.carrier_service
	record.awb_number = shipment.tracking_number
	record.pickup_date = shipment.ship_date or nowdate()
	if shipment.freight_amount is not None:
		record.shipment_amount = shipment.freight_amount

	if shipment.weight:
		factor = KG_PER_LB if shipment.weight_unit == "lb" else 1
		record.append("shipment_parcel", {"weight": shipment.weight * factor, "count": 1})

	if not record.description_of_content:
		record.description_of_content = ", ".join(
			f"{number(row.qty):g} x {row.item_code}" for row in note.get("items")
		)

	record.insert(ignore_mandatory=True)
	return record.name
