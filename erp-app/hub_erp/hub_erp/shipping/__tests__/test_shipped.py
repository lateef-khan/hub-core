# License: MIT
"""The shipped step (`shipping/shipped.py`), against docs/erp-app/fulfillment-points.md ("Shipped: the way back in") and the ERP's
own mappers: `make_delivery_note` (a reserved line at its reserved quantity, any other at what is left to deliver) and
`make_shipment` (the note's value of goods)."""

import copy
import sys
from datetime import date
from unittest import mock

import pytest

from hub_erp.shipping import actions
from hub_erp.shipping import shipped as module
from hub_erp.shipping.types.ship_refused import ShipRefused
from hub_erp.shipping.types.shipment import Shipment

TODAY = "2026-11-19"


class Row(dict):
	"""A record as the framework gives it: a dict whose keys read and write as attributes too."""

	__getattr__ = dict.get
	__setattr__ = dict.__setitem__

	def set(self, field, value):
		self[field] = value


class Refused(Exception):
	"""What the ERP's own checks raise here."""


def order_line(name, item, qty, conversion_factor=1, reserved=None, delivered_by_supplier=0, point=""):
	return Row(
		fulfillment_point=point,
		name=name,
		item_code=item,
		qty=qty,
		uom="Nos" if conversion_factor == 1 else "Box",
		conversion_factor=conversion_factor,
		stock_qty=qty * conversion_factor,
		delivered_qty=0,
		stock_reserved_qty=qty * conversion_factor if reserved is None else reserved,
		delivered_by_supplier=delivered_by_supplier,
		warehouse="Stores",
	)


class Note(Row):
	"""A Delivery Note as the framework's Document has it."""

	@property
	def items(self):
		"""The child table, as a Document's attribute."""
		return self["items"]

	def get(self, field, default=None):
		return dict.get(self, field, default)

	def insert(self):
		self.site.insert_note(self)
		return self

	def submit(self):
		self.site.submit_note(self)

	def add_comment(self, _kind, text):
		self.site.comments.append((self.name, text))


class ShipmentRecord(Row):
	"""The ERP's Shipment, as `make_shipment` maps it from a submitted note."""

	def append(self, table, row):
		self.setdefault(table, []).append(Row(row))

	def insert(self, ignore_mandatory=False):
		self.site.shipments.append(self)
		return self


class Site:
	"""SO-1, submitted, its lines, its Delivery Notes and Shipments, the Transporters, and Stock Settings. A savepoint
	keeps a copy that a rollback puts back, as the database does."""

	def __init__(self):
		self.order = Row(name="SO-1", docstatus=1, status="To Deliver and Bill", per_delivered=0)
		self.lines = [
			order_line("SO-1-line-1", "BOLT", 4),
			# Sold in boxes of 12: the ERP's stock units are the line's quantity times 12.
			order_line("SO-1-line-2", "NUT", 2, conversion_factor=12),
			order_line("SO-1-line-3", "WASHER", 3),
			order_line("SO-1-line-4", "WASHER", 2),
			order_line("SO-1-line-5", "VALVE", 1, delivered_by_supplier=1),
		]
		self.notes = {}
		self.shipments = []
		self.comments = []
		self.transporters = {"United Parcel Service": "UPS Inc.", "Freight Co": "Freight Co"}
		self.carrier_hook = {}
		self.reservation = 1
		self.non_stock = set()
		# Each Fulfillment Point's type; a line with no point is shipped by us.
		self.point_types = {}
		self.saved = None
		self.refuse_submit = None

	# The framework's database: a savepoint and its rollback.

	def savepoint(self, name):
		self.saved = (name, self.state())

	def rollback(self, save_point=None):
		name, (order, lines, notes, shipments, comments) = self.saved
		assert save_point == name
		self.order, self.lines, self.comments = Row(order), [Row(line) for line in lines], comments
		self.notes = {}
		for note_name, values in notes.items():
			note = self.new_note([Row(row) for row in values.pop("items")])
			note.update(values)
			self.notes[note_name] = note

		self.shipments = shipments

	def state(self):
		"""What the database holds, as plain values."""
		return copy.deepcopy(
			(
				dict(self.order),
				[dict(line) for line in self.lines],
				{
					name: {**dict(note), "items": [dict(row) for row in note["items"]], "flags": None}
					for name, note in self.notes.items()
				},
				[dict(record) for record in self.shipments],
				list(self.comments),
			)
		)

	# Notes as the pack flow and a partner send leave them.

	def draft(self, lines, **fields):
		"""A saved draft note holding `lines` (order line, quantity in its unit)."""
		note = self.new_note(
			[self.mapped(self.line(name), qty * self.line(name).conversion_factor) for name, qty in lines]
		)
		note.update(fields)
		note.insert()
		return note.name

	def line(self, name):
		return next(row for row in self.lines if row.name == name)

	def mapped(self, line, stock_qty):
		return Row(
			so_detail=line.name,
			item_code=line.item_code,
			qty=stock_qty / line.conversion_factor,
			stock_qty=stock_qty,
			uom=line.uom,
			conversion_factor=line.conversion_factor,
			warehouse=line.warehouse,
			against_sales_order="SO-1",
			grand_total=0,
		)

	def new_note(self, items):
		note = Note(name=None, docstatus=0, items=items, lr_no=None, transporter=None, flags=Row())
		object.__setattr__(note, "site", self)
		return note

	def insert_note(self, note):
		note["name"] = f"MAT-DN-{len(self.notes) + 1:05d}"
		self.notes[note.name] = note

	def submit_note(self, note):
		"""The ERP's submit: its checks, then the stock leaves; then a partner send's own `make_backorder` keeps the
		rest under the send's reference, still Sent."""
		if self.refuse_submit:
			raise Refused(self.refuse_submit)

		before = self.notes[note.name]
		note["docstatus"] = 1
		self.notes[note.name] = note
		for row in note["items"]:
			ordered = self.line(row.so_detail)
			ordered["delivered_qty"] += row.qty
			ordered["stock_reserved_qty"] = max(ordered.stock_reserved_qty - row.stock_qty, 0)

		if note.get("fulfillment_point"):
			held = {row.so_detail: row.stock_qty for row in before["items"]}
			for row in note["items"]:
				held[row.so_detail] -= row.stock_qty

			rest = [(line, qty / self.line(line).conversion_factor) for line, qty in held.items() if qty > 0]
			if rest:
				self.draft(
					rest,
					fulfillment_point=note.fulfillment_point,
					partner_status="Sent",
					partner_backorder_of=note.get("partner_backorder_of") or note.name,
				)

	# The ERP's mappers.

	def make_delivery_note(self, order, kwargs=None):
		"""Every line left to deliver and not drop shipped: a reserved one at its reserved stock when `for_reserved_stock`,
		any other at what is left."""
		assert order == "SO-1"
		items = []
		for line in self.lines:
			left = (line.qty - line.delivered_qty) * line.conversion_factor
			if line.delivered_by_supplier or left <= 0:
				continue

			reserved = kwargs["for_reserved_stock"] and line.stock_reserved_qty
			items.append(self.mapped(line, reserved or left))

		return self.new_note(items)

	def make_shipment(self, note):
		assert self.notes[note].docstatus == 1
		record = ShipmentRecord(
			doctype="Shipment",
			shipment_delivery_note=[Row(delivery_note=note)],
			shipment_parcel=[],
			description_of_content=None,
		)
		object.__setattr__(record, "site", self)
		return record

	# What the module asks the framework.

	def get_all(self, doctype, filters=None, fields=None, pluck=None, order_by=None, **_kwargs):
		if doctype == "Sales Order Item":
			rows = [Row(line, parent="SO-1", parenttype="Sales Order") for line in self.lines]
		elif doctype == "Delivery Note Item":
			rows = [
				Row(item, parent=name, parenttype="Delivery Note")
				for name, note in self.notes.items()
				for item in note["items"]
			]
		else:
			rows = list(self.notes.values())

		rows = [row for row in rows if matches(row, filters or {})]
		if pluck:
			return [row[pluck] for row in rows]
		return [Row({field: row.get(field) for field in fields}) for row in rows]

	def get_value(self, doctype, name, fields=None, as_dict=False, **_kwargs):
		if doctype == "Sales Order":
			return Row({field: self.order[field] for field in fields}) if name == self.order.name else None
		if doctype == "Supplier":
			# The database compares text without regard to case.
			field, wanted = next((field, value) for field, value in name.items() if field != "is_transporter")
			suppliers = [Row(name=key, supplier_name=value) for key, value in self.transporters.items()]
			return next((row.name for row in suppliers if row[field].casefold() == wanted.casefold()), None)
		raise AssertionError(doctype)

	def get_doc(self, doctype, name):
		assert doctype == "Delivery Note"
		note = self.new_note(copy.deepcopy(self.notes[name]["items"]))
		note.update(
			{field: value for field, value in dict.items(self.notes[name]) if field not in ("items", "flags")}
		)
		return note

	def write_tracking(self, doctype, name, text):
		assert doctype == "Delivery Note" and self.notes[name].docstatus == 0
		self.notes[name]["lr_no"] = text

	def note(self, name):
		return self.notes[name]

	def lines_of(self, name):
		return [(row.so_detail, row.qty) for row in self.notes[name]["items"]]


def matches(row, filters) -> bool:
	for field, wanted in filters.items():
		operator, target = wanted if isinstance(wanted, tuple) else ("=", wanted)
		value = row.get(field)
		if not (value in target if operator == "in" else value == target):
			return False

	return True


@pytest.fixture
def site():
	site = Site()
	erpnext = {
		"erpnext.selling.doctype.sales_order.sales_order": mock.Mock(
			make_delivery_note=site.make_delivery_note
		),
		"erpnext.stock.doctype.delivery_note.delivery_note": mock.Mock(make_shipment=site.make_shipment),
	}
	with (
		mock.patch.dict(sys.modules, erpnext),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "nowdate", return_value=TODAY),
		mock.patch.object(module, "order_lines", side_effect=lambda _name: site.lines),
		mock.patch.object(module, "write_tracking", side_effect=site.write_tracking),
		mock.patch.object(module, "hook_settings", side_effect=lambda _key: site.carrier_hook),
		# A pick sheet's rest is made by the pack flow's own `actions.pick_sheet`, against the same site.
		mock.patch.object(actions, "frappe", frappe),
		mock.patch.object(actions, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(actions, "is_stock_item", side_effect=lambda code: code not in site.non_stock),
		mock.patch.object(
			actions, "point_type", side_effect=lambda point: site.point_types.get(point, "Ship")
		),
		mock.patch.object(actions, "scans_parts", return_value=True),
	):
		frappe.get_all.side_effect = site.get_all
		frappe.db.get_value.side_effect = site.get_value
		frappe.db.get_single_value.side_effect = lambda _doctype, _field: site.reservation
		frappe.db.savepoint.side_effect = site.savepoint
		frappe.db.rollback.side_effect = site.rollback
		frappe.get_doc.side_effect = site.get_doc
		yield site


def shipment(**fields):
	return Shipment(**{"tracking_number": "1Z999", **fields})


# A partner send ships.


def test_a_partner_ships_its_whole_send_and_the_note_is_submitted_with_the_tracking_number(site):
	sent = site.draft([("SO-1-line-1", 4)], fulfillment_point="Partner ships", partner_status="Sent")

	assert module.ship(shipment(reference=sent, carrier="Freight Co")) == sent
	assert (site.note(sent).docstatus, site.note(sent).lr_no, site.note(sent).transporter) == (
		1,
		"1Z999",
		"Freight Co",
	)


def test_a_partner_ships_part_of_its_send_and_the_rest_waits_under_the_same_reference(site):
	sent = site.draft(
		[("SO-1-line-1", 4), ("SO-1-line-3", 3)], fulfillment_point="Partner ships", partner_status="Sent"
	)

	module.ship(shipment(reference=sent, lines=[{"so_detail": "SO-1-line-1", "qty": 1}]))

	assert site.lines_of(sent) == [("SO-1-line-1", 1)]
	rest = [note for note in site.notes.values() if note.docstatus == 0]
	assert [(note.partner_backorder_of, note.partner_status, site.lines_of(note.name)) for note in rest] == [
		(sent, "Sent", [("SO-1-line-1", 3), ("SO-1-line-3", 3)])
	]


def test_the_rest_of_a_part_ship_ships_later_under_the_first_notes_reference(site):
	sent = site.draft([("SO-1-line-1", 4)], fulfillment_point="Partner ships", partner_status="Sent")
	module.ship(shipment(reference=sent, lines=[{"so_detail": "SO-1-line-1", "qty": 1}]))

	rest = module.ship(shipment(reference=sent, tracking_number="1Z888"))

	assert rest != sent
	assert (site.note(rest).docstatus, site.lines_of(rest)) == (1, [("SO-1-line-1", 3)])


# A label program ships a pick sheet.


def test_a_pick_sheet_ships_whole_by_its_order(site):
	sheet = site.draft([("SO-1-line-1", 4), ("SO-1-line-2", 2)], ship_queue_scan=1)

	assert module.ship(shipment(sales_order="SO-1")) == sheet
	assert (site.note(sheet).docstatus, site.lines_of(sheet)) == (1, [("SO-1-line-1", 4), ("SO-1-line-2", 2)])


def test_a_pick_sheet_ships_part_and_the_rest_stays_on_a_new_pick_sheet(site):
	sheet = site.draft([("SO-1-line-1", 4), ("SO-1-line-2", 2)], ship_queue_scan=1)

	module.ship(shipment(sales_order="SO-1", lines=[{"item_code": "NUT", "qty": 1}]))

	assert site.lines_of(sheet) == [("SO-1-line-2", 1)]
	rest = [note for note in site.notes.values() if note.docstatus == 0]
	assert [(note.ship_queue_scan, site.lines_of(note.name)) for note in rest] == [
		(1, [("SO-1-line-1", 4), ("SO-1-line-2", 1)])
	]
	assert site.comments == [(sheet, f"Shipped part: the rest is in {rest[0].name}.")]


def test_a_pickup_points_pick_sheet_ships_part_and_the_rest_waits_for_hand_over(site):
	site.point_types["Counter"] = "Pickup"
	site.line("SO-1-line-1")["fulfillment_point"] = "Counter"
	sheet = site.draft([("SO-1-line-1", 4)], ship_queue_hand_over=1)

	module.ship(shipment(sales_order="SO-1", lines=[{"item_code": "BOLT", "qty": 1}]))

	rest = [note for note in site.notes.values() if note.docstatus == 0]
	assert [(note.ship_queue_hand_over, site.lines_of(note.name)) for note in rest] == [
		(1, [("SO-1-line-1", 3)])
	]
	assert site.lines_of(sheet) == [("SO-1-line-1", 1)]


@pytest.mark.parametrize(
	("reservation", "reserved", "stock_item"),
	[
		pytest.param(1, 4, True, id="fully reserved"),
		pytest.param(1, 2, True, id="partly reserved"),
		pytest.param(1, 0, True, id="not reserved"),
		pytest.param(0, 0, True, id="reservation off"),
		pytest.param(1, 0, False, id="not a stock item"),
	],
)
def test_a_part_ship_loses_no_quantity_whatever_the_lines_reservation(
	site, reservation, reserved, stock_item
):
	"""Per order line, what shipped and what stays on the rest draft add up to what the draft held, never more."""
	site.reservation = reservation
	site.line("SO-1-line-1")["stock_reserved_qty"] = reserved
	if not stock_item:
		site.non_stock.add("BOLT")

	held = [("SO-1-line-1", 4), ("SO-1-line-2", 2)]
	draft = site.draft(held)

	module.ship(shipment(sales_order="SO-1", lines=[{"item_code": "BOLT", "qty": 1}]))

	rest = [note.name for note in site.notes.values() if note.docstatus == 0]
	for line, qty in held:
		shipped = sum(row_qty for name, row_qty in site.lines_of(draft) if name == line)
		kept = sum(row_qty for note in rest for name, row_qty in site.lines_of(note) if name == line)
		assert (shipped + kept, kept <= qty) == (qty, True)


def test_a_pick_sheets_rest_lists_its_lines_in_bin_order(site):
	site.line("SO-1-line-1")["warehouse"] = "Bin B"
	site.line("SO-1-line-2")["warehouse"] = "Bin A"
	site.draft([("SO-1-line-1", 4), ("SO-1-line-2", 2), ("SO-1-line-3", 3)])

	module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-3", "qty": 3}]))

	rest = [note for note in site.notes.values() if note.docstatus == 0]
	assert [site.lines_of(note.name) for note in rest] == [[("SO-1-line-2", 2), ("SO-1-line-1", 4)]]


def test_an_item_on_two_lines_ships_first_from_the_line_its_open_note_holds(site):
	sheet = site.draft([("SO-1-line-4", 2)])

	assert module.ship(shipment(sales_order="SO-1", lines=[{"item_code": "WASHER", "qty": 1}])) == sheet
	assert site.lines_of(sheet) == [("SO-1-line-4", 1)]


# No open note: a new one from the order.


def test_with_no_open_note_a_new_note_holds_only_what_shipped_in_the_order_lines_units(site):
	name = module.ship(
		shipment(
			sales_order="SO-1",
			lines=[{"so_detail": "SO-1-line-2", "qty": 1}, {"item_code": "BOLT", "qty": 3}],
		)
	)

	note = site.note(name)
	assert (note.docstatus, note.lr_no) == (1, "1Z999")
	# One box of 12 nuts, and 3 bolts.
	assert [(row.so_detail, row.qty, row.stock_qty) for row in note["items"]] == [
		("SO-1-line-1", 3, 3),
		("SO-1-line-2", 1, 12),
	]


def test_an_item_on_two_lines_ships_from_the_first_line_first(site):
	name = module.ship(shipment(sales_order="SO-1", lines=[{"item_code": "WASHER", "qty": 4}]))

	assert site.lines_of(name) == [("SO-1-line-3", 3), ("SO-1-line-4", 1)]


def test_with_no_lines_and_no_open_note_the_whole_rest_of_the_order_ships(site):
	# The drop shipped valve is the supplier's to deliver.
	name = module.ship(shipment(sales_order="SO-1"))

	assert site.lines_of(name) == [
		("SO-1-line-1", 4),
		("SO-1-line-2", 2),
		("SO-1-line-3", 3),
		("SO-1-line-4", 2),
	]


def test_with_stock_reservation_on_the_new_note_takes_the_reserved_stock_only(site):
	site.line("SO-1-line-1")["stock_reserved_qty"] = 2

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 3}]))

	assert refused.value.code == ShipRefused.MORE_THAN_LEFT


def test_with_stock_reservation_off_the_new_note_takes_what_is_left_to_deliver(site):
	site.reservation = 0
	site.line("SO-1-line-1")["stock_reserved_qty"] = 2

	name = module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 3}]))

	assert site.lines_of(name) == [("SO-1-line-1", 3)]


# The ERP's Shipment.


def test_the_note_gets_one_erpnext_shipment_with_the_carrier_the_tracking_and_the_freight(site):
	name = module.ship(
		shipment(
			sales_order="SO-1",
			carrier="UPS",
			carrier_service="Ground",
			ship_date="2026-11-18",
			weight=10,
			weight_unit="kg",
			freight_amount=12.5,
		)
	)

	[record] = site.shipments
	assert record.shipment_delivery_note == [Row(delivery_note=name)]
	assert (record.carrier, record.carrier_service, record.awb_number, record.pickup_date) == (
		"UPS",
		"Ground",
		"1Z999",
		date(2026, 11, 18),
	)
	assert record.shipment_amount == 12.5
	assert record.shipment_parcel == [Row(weight=10, count=1)]


def test_a_weight_in_pounds_goes_on_the_parcel_in_kilograms(site):
	module.ship(shipment(sales_order="SO-1", weight=10, weight_unit="lb"))

	# A pound is 0.45359237 kg exactly (the international pound).
	assert site.shipments[0].shipment_parcel[0].weight == pytest.approx(4.5359237)


def test_with_no_ship_date_the_shipment_left_today_and_with_no_weight_it_has_no_parcel(site):
	module.ship(shipment(sales_order="SO-1"))

	assert (site.shipments[0].pickup_date, site.shipments[0].shipment_parcel) == (TODAY, [])


# The Transporter.


def test_the_company_maps_a_carrier_text_to_its_transporter_in_any_case(site):
	site.carrier_hook = {"UPS": "United Parcel Service"}

	name = module.ship(shipment(sales_order="SO-1", carrier="ups"))

	assert site.note(name).transporter == "United Parcel Service"


def test_a_carrier_text_that_is_a_transporters_supplier_name_sets_it(site):
	name = module.ship(shipment(sales_order="SO-1", carrier="UPS Inc."))

	assert site.note(name).transporter == "United Parcel Service"


def test_a_carrier_that_names_no_transporter_leaves_the_one_the_packer_chose(site):
	sheet = site.draft([("SO-1-line-1", 4)], transporter="Freight Co")

	module.ship(shipment(sales_order="SO-1", carrier="Bike courier"))

	assert site.note(sheet).transporter == "Freight Co"
	assert site.shipments[0].carrier == "Bike courier"


# A message sent twice.


def test_the_same_tracking_number_again_returns_the_note_and_changes_nothing(site):
	first = module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 1}]))
	before = site.state()

	assert module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 1}])) == first
	assert site.state() == before


def test_a_replay_of_a_fully_shipped_order_by_its_reference_returns_the_note(site):
	sent = site.draft([("SO-1-line-1", 4)], fulfillment_point="Partner ships", partner_status="Sent")
	module.ship(shipment(reference=sent))
	site.order["per_delivered"] = 100

	assert module.ship(shipment(reference=sent)) == sent
	assert len(site.shipments) == 1


# Refusals: nothing is written.


@pytest.mark.parametrize(
	("order", "code"),
	[
		({"docstatus": 0}, ShipRefused.NOT_SUBMITTED),
		({"status": "On Hold"}, ShipRefused.ON_HOLD),
		({"status": "Closed"}, ShipRefused.CLOSED),
		({"per_delivered": 100}, ShipRefused.FULLY_SHIPPED),
	],
)
def test_an_order_that_does_not_ship_is_refused(site, order, code):
	site.order.update(order)

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-1"))

	assert refused.value.code == code


@pytest.mark.parametrize(
	("fields", "code"),
	[
		({"sales_order": "SO-404"}, ShipRefused.NOT_FOUND),
		({"reference": "MAT-DN-404"}, ShipRefused.NOT_FOUND),
		(
			{"sales_order": "SO-1", "lines": [{"so_detail": "SO-2-line-1", "qty": 1}]},
			ShipRefused.NOT_ON_ORDER,
		),
		({"sales_order": "SO-1", "lines": [{"item_code": "GASKET", "qty": 1}]}, ShipRefused.NOT_ON_ORDER),
		(
			{"sales_order": "SO-1", "lines": [{"so_detail": "SO-1-line-1", "qty": 5}]},
			ShipRefused.MORE_THAN_LEFT,
		),
		({"sales_order": "SO-1", "lines": [{"item_code": "WASHER", "qty": 6}]}, ShipRefused.MORE_THAN_LEFT),
		# The supplier delivers a drop shipped line.
		(
			{"sales_order": "SO-1", "lines": [{"so_detail": "SO-1-line-5", "qty": 1}]},
			ShipRefused.MORE_THAN_LEFT,
		),
	],
)
def test_a_shipment_the_order_does_not_have_is_refused(site, fields, code):
	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(**fields))

	assert refused.value.code == code
	assert (site.notes, site.shipments) == ({}, [])


def test_a_note_cannot_ship_more_than_it_holds(site):
	sheet = site.draft([("SO-1-line-1", 2)])

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 3}]))

	assert refused.value.code == ShipRefused.MORE_THAN_LEFT
	assert site.note(sheet).docstatus == 0


@pytest.mark.parametrize(
	"lines",
	[
		# On two open notes.
		[{"so_detail": "SO-1-line-1", "qty": 1}, {"so_detail": "SO-1-line-3", "qty": 1}],
		# One on a note and one on none.
		[{"so_detail": "SO-1-line-1", "qty": 1}, {"so_detail": "SO-1-line-4", "qty": 1}],
	],
)
def test_lines_not_on_one_note_are_refused(site, lines):
	site.draft([("SO-1-line-1", 4)])
	site.draft([("SO-1-line-3", 3)])

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-1", lines=lines))

	assert refused.value.code == ShipRefused.SEVERAL_NOTES


def test_with_no_lines_an_order_with_two_open_notes_is_refused(site):
	site.draft([("SO-1-line-1", 4)])
	site.draft([("SO-1-line-3", 3)])

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-1"))

	assert refused.value.code == ShipRefused.SEVERAL_NOTES


def test_a_reference_with_no_open_note_left_is_refused(site):
	sent = site.draft([("SO-1-line-1", 4)], fulfillment_point="Partner ships", partner_status="Sent")
	module.ship(shipment(reference=sent))

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(reference=sent, tracking_number="1Z888"))

	assert refused.value.code == ShipRefused.NO_OPEN_NOTE


def test_a_reference_of_another_order_is_refused(site):
	sent = site.draft([("SO-1-line-1", 4)], fulfillment_point="Partner ships", partner_status="Sent")

	with pytest.raises(ShipRefused) as refused:
		module.ship(shipment(sales_order="SO-2", reference=sent))

	assert refused.value.code == ShipRefused.NOT_FOUND


def test_when_erpnext_refuses_the_submit_nothing_is_written(site):
	site.refuse_submit = "Scan every part before you submit."

	with pytest.raises(Refused):
		module.ship(shipment(sales_order="SO-1", lines=[{"so_detail": "SO-1-line-1", "qty": 1}]))

	assert (site.notes, site.shipments) == ({}, [])
