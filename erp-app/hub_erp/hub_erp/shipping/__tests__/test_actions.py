# License: MIT

import json
import sys
from unittest import mock

import pytest

from hub_erp.ask_first import answers as ask_first_answers
from hub_erp.ask_first import questions as ask_first_questions
from hub_erp.shipping import actions as module


class Row(dict):
	__getattr__ = dict.get


class Refused(Exception):
	"""Stands in for frappe.ValidationError, which the ERP raises when it refuses a document."""


@pytest.fixture
def site():
	"""Three orders. SO-2 has priority, so the queue takes it first whatever was ticked first."""
	state = {
		"orders": [
			Row(name="SO-1", ship_priority=0, delivery_date="2026-10-20"),
			Row(name="SO-2", ship_priority=1, delivery_date="2026-10-29"),
			Row(name="SO-3", ship_priority=0, delivery_date="2026-10-25"),
		],
		"stages": {"SO-1": "Ready", "SO-2": "Ready", "SO-3": "Back ordered"},
		"part_shipments": False,
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(
			module, "refresh_works", side_effect=lambda name, part_shipments=None: {"": state["stages"][name]}
		),
		mock.patch.object(module, "scans_parts", return_value=True),
		mock.patch.object(module, "part_shipments_allowed", side_effect=lambda: state["part_shipments"]),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
	):
		frappe.ValidationError = Refused
		frappe.parse_json = json.loads
		frappe.get_all.side_effect = lambda doctype, **kwargs: (
			[row for row in state["orders"] if row.name in kwargs["filters"]["name"][1]]
			if doctype == "Sales Order"
			else order_lines(kwargs, state.get("reserved"))
		)
		yield frappe, state


def order_lines(kwargs, reserved=None):
	"""The lines of the order the query asks for, all on no point: only line 1 has stock reserved, unless `reserved`
	names the reserved lines."""
	parent = kwargs["filters"]["parent"]
	names = reserved or [f"{parent}-line-1"]
	rows = [
		Row(name=name, fulfillment_point="", stock_reserved_qty=1 if name in names else 0)
		for name in [*names, *(f"{parent}-line-{idx}" for idx in (1, 2, 3))]
	]
	if kwargs.get("pluck"):
		return [row[kwargs["pluck"]] for row in rows]
	return rows


@pytest.fixture
def erpnext():
	"""The ERP's own mappers, as the actions import them."""
	selling = mock.MagicMock()
	reservation = mock.MagicMock()
	with mock.patch.dict(
		sys.modules,
		{
			"erpnext.selling.doctype.sales_order.sales_order": selling,
			"erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry": reservation,
		},
	):
		yield selling, reservation


def delivery_note(order):
	note = mock.Mock(
		items=[
			Row(item_code="BOLT", so_detail=f"{order}-line-1", idx=1),
			Row(item_code="NUT", so_detail=f"{order}-line-2", idx=2),
			Row(item_code="SERVICE", so_detail=f"{order}-line-3", idx=3),
		]
	)
	note.name = f"DN-{order}"
	return note


def test_pick_sheets_are_made_for_ready_orders_in_queue_order(site, erpnext):
	_frappe, _state = site
	selling, _reservation = erpnext
	selling.make_delivery_note.side_effect = lambda name, kwargs: delivery_note(name)
	result = module.make_pick_sheets('["SO-1", "SO-3", "SO-2"]')
	assert result["delivery_notes"] == ["DN-SO-2", "DN-SO-1"]
	assert result["skipped"] == [{"order": "SO-3", "stage": "Back ordered", "reason": ""}]
	assert selling.make_delivery_note.call_args.kwargs == {"kwargs": {"for_reserved_stock": 1}}


@pytest.fixture
def ask_first(site):
	"""A company app that asks who picked the orders (`hub_erp_ask_first`), from two packers."""
	frappe, _state = site
	frappe.get_hooks.side_effect = lambda key: (
		{
			"make_pick_sheets": [
				{
					"fieldname": "packer",
					"label": "Picked By",
					"fieldtype": "Select",
					"reqd": 1,
					"options": "EMP-1\nEMP-2",
				}
			]
		}
		if key == "hub_erp_ask_first"
		else []
	)
	frappe.flags = {}
	with (
		mock.patch.object(ask_first_answers, "frappe", frappe),
		mock.patch.object(ask_first_questions, "frappe", frappe),
		mock.patch.object(ask_first_answers, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = lambda message, *args, **kwargs: (_ for _ in ()).throw(Refused(message))
		yield


def test_the_company_code_has_the_answers_while_each_pick_sheet_is_saved(site, erpnext, ask_first):
	selling, _reservation = erpnext
	note = delivery_note("SO-1")
	selling.make_delivery_note.return_value = note
	seen = []
	note.insert.side_effect = lambda: seen.append(ask_first_answers.current_answers("make_pick_sheets"))

	module.make_pick_sheets(["SO-1"], answers='{"packer": "EMP-2"}')

	assert seen == [{"packer": "EMP-2"}]
	assert ask_first_answers.current_answers("make_pick_sheets") is None


def test_a_wrong_answer_makes_no_pick_sheet(site, erpnext, ask_first):
	selling, _reservation = erpnext

	with pytest.raises(Refused):
		module.make_pick_sheets(["SO-1"], answers={"packer": "EMP-9"})

	selling.make_delivery_note.assert_not_called()


def test_an_order_awaiting_payment_gets_no_pick_sheet(site, erpnext):
	_frappe, state = site
	selling, _reservation = erpnext
	state["stages"]["SO-1"] = "Awaiting payment"
	result = module.make_pick_sheets(["SO-1"])
	assert result["delivery_notes"] == []
	assert result["skipped"] == [{"order": "SO-1", "stage": "Awaiting payment", "reason": ""}]
	selling.make_delivery_note.assert_not_called()


def test_a_pick_sheet_carries_only_reserved_stock_and_the_non_stock_lines(site, erpnext):
	_frappe, _state = site
	selling, _reservation = erpnext
	note = delivery_note("SO-1")
	selling.make_delivery_note.return_value = note
	module.make_pick_sheets(["SO-1"])
	# Only SO-1-line-1 is reserved; NUT has nothing reserved, and SERVICE is not a stock item.
	assert [(row.item_code, row.idx) for row in note.items] == [("BOLT", 1), ("SERVICE", 2)]
	note.insert.assert_called_once()


def test_a_partner_points_note_carries_only_the_lines_it_is_given_with_no_scan_check(site, erpnext):
	# A partner send names the order lines it sends; the partner, not our packer, picks them.
	selling, _reservation = erpnext
	note = delivery_note("SO-1")
	selling.make_delivery_note.return_value = note
	with mock.patch.object(module, "point_type", return_value="Partner"):
		made = module.pick_sheet("SO-1", "", {"SO-1-line-1", "SO-1-line-2"})

	# SO-1-line-2 has nothing reserved, and the service SO-1-line-3 is not one of the lines given.
	assert [(row.item_code, row.idx) for row in made.items] == [("BOLT", 1)]
	assert mock.call("ship_queue_scan", 1) not in note.set.call_args_list
	note.insert.assert_not_called()


def test_a_pick_sheet_lists_its_lines_in_bin_order_with_the_lines_that_have_no_bin_last(site, erpnext):
	frappe, _state = site
	selling, _reservation = erpnext
	note = mock.Mock(
		items=[
			Row(item_code="BOLT", so_detail="L1", warehouse="Shelf C - CO", idx=1),
			Row(item_code="SERVICE", so_detail="L2", warehouse=None, idx=2),
			Row(item_code="NUT", so_detail="L3", warehouse="Shelf A - CO", idx=3),
			Row(item_code="AXLE", so_detail="L4", warehouse="Shelf B - CO", idx=4),
			Row(item_code="WASHER", so_detail="L5", warehouse="Shelf A - CO", idx=5),
		]
	)
	selling.make_delivery_note.return_value = note
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[Row(name="SO-1", ship_priority=0, delivery_date="2026-10-20")]
		if doctype == "Sales Order"
		else order_lines(kwargs, ["L1", "L3", "L4", "L5"]) + [Row(name="L2", fulfillment_point="")]
	)
	module.make_pick_sheets(["SO-1"])
	assert [(row.item_code, row.idx) for row in note.items] == [
		("NUT", 1),
		("WASHER", 2),
		("AXLE", 3),
		("BOLT", 4),
		("SERVICE", 5),
	]


def test_a_pick_sheet_is_marked_for_the_scan_check(site, erpnext):
	_frappe, _state = site
	selling, _reservation = erpnext
	note = delivery_note("SO-1")
	selling.make_delivery_note.return_value = note
	module.make_pick_sheets(["SO-1"])
	note.set.assert_called_once_with("ship_queue_scan", 1)


def test_an_order_erpnext_refuses_is_rolled_back_and_the_others_go_on(site, erpnext):
	frappe, _state = site
	selling, _reservation = erpnext

	def make(name, kwargs):
		if name == "SO-2":
			raise Refused("SO-2 is out of date")
		return delivery_note(name)

	selling.make_delivery_note.side_effect = make
	result = module.make_pick_sheets(["SO-1", "SO-2"])
	assert result["delivery_notes"] == ["DN-SO-1"]
	assert result["failed"] == [{"order": "SO-2", "error": "SO-2 is out of date"}]
	frappe.db.rollback.assert_called_once_with(save_point=module.SAVEPOINT)


def back_ordered_order(name, reserve_stock=1):
	order = mock.Mock(
		items=[
			Row(
				name=f"{name}-line-1",
				item_code="BOLT",
				warehouse="Bin A",
				stock_qty=4,
				delivered_qty=0,
				conversion_factor=1,
				reserve_stock=reserve_stock,
			),
		]
	)
	order.name = name
	return order


@pytest.fixture
def back_orders(site, erpnext):
	"""SO-1 and SO-3 back ordered, each needing 4 BOLT in Bin A, with `free` BOLT free to reserve."""
	frappe, state = site
	_selling, reservation = erpnext
	state["stages"] = {"SO-1": "Back ordered", "SO-2": "Ready", "SO-3": "Back ordered"}
	orders = {name: back_ordered_order(name) for name in ("SO-1", "SO-2", "SO-3")}
	stock = {"free": 4, "reserved": {}}
	reservation.get_sre_reserved_qty_details_for_voucher.side_effect = lambda doctype, name: stock[
		"reserved"
	].get(name, {})
	reservation.get_available_qty_to_reserve.side_effect = lambda item, warehouse: stock["free"]
	frappe.get_doc.side_effect = lambda doctype, name: orders[name]
	frappe.get_cached_value.return_value = 0

	def reserve(order):
		def run(notify):
			line = order.items[0]
			if not line.reserve_stock:
				return
			reserved = stock["reserved"].setdefault(order.name, {})
			taken = min(stock["free"], line.stock_qty - reserved.get(line.name, 0))
			stock["free"] -= taken
			reserved[line.name] = reserved.get(line.name, 0) + taken
			if reserved[line.name] >= line.stock_qty:
				state["stages"][order.name] = "Ready"

		return run

	for order in orders.values():
		order.create_stock_reservation_entries.side_effect = reserve(order)
	yield orders, stock


def test_fill_whole_orders_first_gives_the_stock_to_the_first_order_and_skips_the_next(back_orders):
	orders, _stock = back_orders
	with mock.patch.object(module, "fill_whole_orders_first", return_value=True):
		result = module.reserve_stock(["SO-3", "SO-1", "SO-2"])
	# SO-1 has the older Delivery Date, so it is first in the queue.
	assert result["reserved"] == [{"order": "SO-1", "stage": "Ready"}]
	assert result["skipped"] == [
		{"order": "SO-2", "stage": "Ready", "reason": ""},
		{"order": "SO-3", "stage": "Back ordered", "reason": "not enough free stock"},
	]
	orders["SO-3"].create_stock_reservation_entries.assert_not_called()


def test_spread_in_queue_order_lets_each_order_take_what_it_can(back_orders):
	_orders, stock = back_orders
	stock["free"] = 6
	with mock.patch.object(module, "fill_whole_orders_first", return_value=False):
		result = module.reserve_stock(["SO-1", "SO-3"])
	assert result["reserved"] == [
		{"order": "SO-1", "stage": "Ready"},
		{"order": "SO-3", "stage": "Back ordered"},
	]
	assert stock["reserved"] == {"SO-1": {"SO-1-line-1": 4}, "SO-3": {"SO-3-line-1": 2}}


def test_spread_in_queue_order_skips_an_order_that_got_no_stock(back_orders):
	_orders, _stock = back_orders
	with mock.patch.object(module, "fill_whole_orders_first", return_value=False):
		result = module.reserve_stock(["SO-1", "SO-3"])
	assert result["reserved"] == [{"order": "SO-1", "stage": "Ready"}]
	assert result["skipped"] == [{"order": "SO-3", "stage": "Back ordered", "reason": "no free stock"}]


def test_spread_in_queue_order_skips_an_order_whose_line_cannot_be_reserved(back_orders):
	orders, _stock = back_orders
	orders["SO-1"] = back_ordered_order("SO-1", reserve_stock=0)
	with mock.patch.object(module, "fill_whole_orders_first", return_value=False):
		result = module.reserve_stock(["SO-1"])
	assert result["reserved"] == []
	assert result["skipped"] == [
		{"order": "SO-1", "stage": "Back ordered", "reason": "a line cannot be reserved"}
	]


def test_an_order_with_a_line_erpnext_will_not_reserve_is_skipped_for_that_reason(back_orders):
	orders, _stock = back_orders
	orders["SO-1"] = back_ordered_order("SO-1", reserve_stock=0)
	with mock.patch.object(module, "fill_whole_orders_first", return_value=True):
		result = module.reserve_stock(["SO-1"])
	assert result["skipped"] == [
		{"order": "SO-1", "stage": "Back ordered", "reason": "a line cannot be reserved"}
	]
	orders["SO-1"].create_stock_reservation_entries.assert_not_called()


def test_a_line_in_a_group_warehouse_cannot_be_reserved(site, erpnext):
	frappe, _state = site
	frappe.get_cached_value.return_value = 1
	lines = module.reserve_lines(back_ordered_order("SO-1"))
	assert module.why_not_filled(lines) == "a line cannot be reserved"


def test_with_part_shipments_a_partly_reserved_ready_order_is_topped_up(site, back_orders):
	_frappe, state = site
	orders, stock = back_orders
	state["part_shipments"] = True
	state["stages"] = {"SO-1": "Ready", "SO-2": "Ready", "SO-3": "Back ordered"}
	# SO-1 has 2 of its 4 reserved, and the 4 free cover the other 2. SO-2 has all 4 reserved.
	stock["reserved"] = {"SO-1": {"SO-1-line-1": 2}, "SO-2": {"SO-2-line-1": 4}}
	with mock.patch.object(module, "fill_whole_orders_first", return_value=True):
		result = module.reserve_stock(["SO-1", "SO-2"])
	assert result["reserved"] == [{"order": "SO-1", "stage": "Ready"}]
	assert result["skipped"] == [{"order": "SO-2", "stage": "Ready", "reason": "every line is reserved"}]
	orders["SO-2"].create_stock_reservation_entries.assert_not_called()


def test_with_whole_orders_only_a_ready_order_is_not_reserved_again(site, back_orders):
	_frappe, state = site
	orders, _stock = back_orders
	state["stages"]["SO-1"] = "Ready"
	result = module.reserve_stock(["SO-1"])
	assert result["skipped"] == [{"order": "SO-1", "stage": "Ready", "reason": ""}]
	orders["SO-1"].create_stock_reservation_entries.assert_not_called()


@pytest.mark.parametrize(
	("action", "right"),
	[(module.make_pick_sheets, "read"), (module.reserve_stock, "write"), (module.hand_over, "read")],
)
def test_an_order_the_user_may_not_open_is_skipped_without_its_stage(site, back_orders, action, right):
	frappe, _state = site
	frappe.has_permission.side_effect = lambda doctype, ptype="read", name=None, **kwargs: (
		not (doctype == "Sales Order" and name == "SO-2")
	)
	result = action(["SO-2"])
	assert result["skipped"] == [{"order": "SO-2", "stage": "", "reason": "no permission for this order"}]
	assert frappe.has_permission.call_args.args == ("Sales Order", right, "SO-2")
	module.refresh_works.assert_not_called()


@pytest.mark.parametrize("action", [module.make_pick_sheets, module.reserve_stock])
def test_each_order_is_locked_before_its_stage_is_read_again(site, back_orders, erpnext, action):
	frappe, _state = site
	selling, _reservation = erpnext
	selling.make_delivery_note.side_effect = lambda name, kwargs: delivery_note(name)
	steps = []
	frappe.db.commit.side_effect = lambda: steps.append("commit")
	frappe.db.get_value.side_effect = lambda doctype, name, field, for_update=False: steps.append(
		("lock", name) if for_update else ("read", name)
	)
	module.refresh_works.side_effect = lambda name, part_shipments=None: (
		steps.append(("stage", name)) or {"": _state["stages"][name]}
	)
	action(["SO-1", "SO-3"])
	for name in ("SO-1", "SO-3"):
		lock = steps.index(("lock", name))
		assert steps[lock - 1 : lock + 2] == ["commit", ("lock", name), ("stage", name)]


def test_an_order_with_no_line_for_the_stock_that_came_in_is_skipped(site, back_orders):
	_frappe, _state = site
	orders, _stock = back_orders
	outcome, entry = module.reserve_order("SO-1", "", None, True, False, {("NUT", "Bin A")})
	assert (outcome, entry) == (
		"skipped",
		{"order": "SO-1", "stage": "Back ordered", "reason": "no line waits for this stock"},
	)
	orders["SO-1"].create_stock_reservation_entries.assert_not_called()


def test_an_order_with_a_line_for_the_stock_that_came_in_is_reserved_with_no_permission_asked(
	site, back_orders
):
	frappe, _state = site
	_orders, _stock = back_orders
	outcome, entry = module.reserve_order("SO-1", "", None, True, False, {("BOLT", "Bin A")})
	assert (outcome, entry) == ("reserved", {"order": "SO-1", "stage": "Ready"})
	frappe.has_permission.assert_not_called()


@pytest.fixture
def two_points(site, erpnext):
	"""SO-1 has BOLT and SERVICE on "Ship queue" and NUT on the partner "Partner ships". Every stock line is reserved."""
	frappe, state = site
	selling, _reservation = erpnext
	points = {"SO-1-line-1": "Ship queue", "SO-1-line-2": "Partner ships", "SO-1-line-3": "Ship queue"}
	state["works"] = {"SO-1": {"Ship queue": "Ready", "Partner ships": "With partner"}}
	module.refresh_works.side_effect = lambda name, part_shipments=None: dict(state["works"][name])
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[row for row in state["orders"] if row.name in kwargs["filters"]["name"][1]]
		if doctype == "Sales Order"
		else [
			Row(name=line, fulfillment_point=point, stock_reserved_qty=0 if line.endswith("3") else 2)
			for line, point in points.items()
		]
	)
	selling.make_delivery_note.side_effect = lambda name, kwargs: delivery_note(name)
	return frappe, state, selling


def test_a_pick_sheet_from_a_points_tab_carries_only_that_points_lines(two_points):
	_frappe, _state, selling = two_points
	notes = []
	selling.make_delivery_note.side_effect = lambda name, kwargs: (
		notes.append(delivery_note(name)) or notes[-1]
	)
	result = module.make_pick_sheets(["SO-1"], point="Ship queue")
	assert result["delivery_notes"] == ["DN-SO-1"]
	assert [row.item_code for row in notes[0].items] == ["BOLT", "SERVICE"]


def test_a_partner_points_work_gets_no_pick_sheet(two_points):
	_frappe, _state, selling = two_points
	result = module.make_pick_sheets(["SO-1"], point="Partner ships")
	assert result["delivery_notes"] == []
	assert result["skipped"] == [{"order": "SO-1", "stage": "With partner", "reason": ""}]
	selling.make_delivery_note.assert_not_called()


def test_with_no_point_each_ready_work_of_the_order_gets_its_own_pick_sheet(two_points):
	_frappe, state, _selling = two_points
	state["works"]["SO-1"] = {"Ship queue": "Ready", "Partner ships": "Ready"}
	result = module.make_pick_sheets(["SO-1"])
	assert result["delivery_notes"] == ["DN-SO-1", "DN-SO-1"]


def test_a_point_without_the_scan_step_makes_a_plain_draft(two_points):
	_frappe, _state, selling = two_points
	notes = []
	selling.make_delivery_note.side_effect = lambda name, kwargs: (
		notes.append(delivery_note(name)) or notes[-1]
	)
	module.scans_parts.return_value = False
	module.make_pick_sheets(["SO-1"], point="Ship queue")
	notes[0].set.assert_not_called()
	notes[0].insert.assert_called_once()


def two_point_order():
	"""SO-1 needing 4 BOLT on "Ship queue" and 3 NUT on "Partner ships", nothing reserved."""
	order = mock.Mock(
		items=[
			Row(
				name="SO-1-line-1",
				item_code="BOLT",
				warehouse="Bin A",
				stock_qty=4,
				delivered_qty=0,
				conversion_factor=1,
				reserve_stock=1,
				fulfillment_point="Ship queue",
			),
			Row(
				name="SO-1-line-2",
				item_code="NUT",
				warehouse="Bin B",
				stock_qty=3,
				delivered_qty=0,
				conversion_factor=1,
				reserve_stock=1,
				fulfillment_point="Partner ships",
			),
		]
	)
	order.name = "SO-1"
	return order


@pytest.fixture
def two_point_stock(two_points, erpnext):
	"""Plenty of free stock. Reserving a line moves its work to Ready (With partner on the partner point)."""
	frappe, state, _selling = two_points
	_selling, reservation = erpnext
	order = two_point_order()
	reserved = {}
	reservation.get_sre_reserved_qty_details_for_voucher.side_effect = lambda doctype, name: dict(reserved)
	reservation.get_available_qty_to_reserve.side_effect = lambda item, warehouse: 10
	frappe.get_doc.side_effect = lambda doctype, name: order
	frappe.get_cached_value.return_value = 0
	shown = {"Ship queue": "Ready", "Partner ships": "With partner"}
	points = {row.name: row.fulfillment_point for row in order.items}

	def reserve(items_details=None, notify=True):
		for detail in items_details or [
			{"sales_order_item": row.name, "qty_to_reserve": row.stock_qty} for row in order.items
		]:
			reserved[detail["sales_order_item"]] = detail["qty_to_reserve"]
			state["works"]["SO-1"][points[detail["sales_order_item"]]] = shown[
				points[detail["sales_order_item"]]
			]

	order.create_stock_reservation_entries.side_effect = reserve
	state["works"]["SO-1"] = {"Ship queue": "Back ordered", "Partner ships": "Back ordered"}
	return order, reserved, state


def test_reserve_stock_from_a_points_tab_reserves_only_that_points_lines(two_point_stock):
	order, reserved, state = two_point_stock
	result = module.reserve_stock(["SO-1"], point="Partner ships")
	assert result["reserved"] == [{"order": "SO-1", "stage": "With partner"}]
	assert reserved == {"SO-1-line-2": 3}
	assert state["works"]["SO-1"]["Ship queue"] == "Back ordered"
	assert order.create_stock_reservation_entries.call_args.kwargs["items_details"] == [
		{
			"sales_order_item": "SO-1-line-2",
			"item_code": "NUT",
			"warehouse": "Bin B",
			"qty_to_reserve": 3,
			"conversion_factor": 1,
		}
	]


def test_reserve_stock_with_no_point_reserves_each_work_of_the_order(two_point_stock, site):
	frappe, _state = site
	_order, reserved, _state = two_point_stock
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[Row(name="SO-1", ship_priority=0, delivery_date="2026-10-20")]
		if doctype == "Sales Order"
		else ["Ship queue", "Partner ships", "Ship queue"]
	)
	result = module.reserve_stock(["SO-1"])
	assert result["reserved"] == [
		{"order": "SO-1", "stage": "Ready"},
		{"order": "SO-1", "stage": "With partner"},
	]
	assert reserved == {"SO-1-line-1": 4, "SO-1-line-2": 3}


def test_with_part_shipments_a_partly_reserved_partner_work_is_topped_up(two_point_stock, site):
	_frappe, state = site
	_order, reserved, works = two_point_stock
	state["part_shipments"] = True
	works["works"]["SO-1"]["Partner ships"] = "With partner"
	result = module.reserve_stock(["SO-1"], point="Partner ships")
	assert result["reserved"] == [{"order": "SO-1", "stage": "With partner"}]
	assert reserved == {"SO-1-line-2": 3}


# A mixed order: BOLT (line 1) is shipped by us from "Ship queue", NUT (line 2) is collected at "Counter". Both are
# reserved. A Pickup point's pick sheet waits for hand-over.
@pytest.fixture
def mixed_order(site, erpnext):
	frappe, _state = site
	selling, _reservation = erpnext
	rows = [
		Row(name="SO-1-line-1", fulfillment_point="Ship queue", stock_reserved_qty=1),
		Row(name="SO-1-line-2", fulfillment_point="Counter", stock_reserved_qty=1),
	]
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[Row(name="SO-1", ship_priority=0, delivery_date="2026-10-20")] if doctype == "Sales Order" else rows
	)

	def make(name, kwargs):
		note = mock.Mock(
			items=[
				Row(item_code="BOLT", so_detail="SO-1-line-1", idx=1, warehouse="Bin A"),
				Row(item_code="NUT", so_detail="SO-1-line-2", idx=2, warehouse="Store"),
			]
		)
		note.name = f"DN-{len(notes) + 1}"
		notes.append(note)
		return note

	notes = []
	selling.make_delivery_note.side_effect = make
	types = {"Ship queue": "Ship", "Counter": "Pickup"}
	with (
		mock.patch.object(
			module,
			"refresh_works",
			side_effect=lambda name, part_shipments=None: {"Ship queue": "Ready", "Counter": "Ready"},
		),
		mock.patch.object(module, "point_type", side_effect=lambda point: types.get(point, "Ship")),
	):
		yield notes


def test_a_mixed_order_gets_one_pick_sheet_for_each_point_with_only_its_own_lines(mixed_order):
	result = module.make_pick_sheets(["SO-1"])
	assert result["delivery_notes"] == ["DN-1", "DN-2"]
	assert [[row.item_code for row in note.items] for note in mixed_order] == [["BOLT"], ["NUT"]]


def test_only_a_pickup_points_pick_sheet_waits_for_hand_over(mixed_order):
	module.make_pick_sheets(["SO-1"])
	ship_note, pickup_note = mixed_order
	assert ("ship_queue_hand_over", 1) not in [call.args for call in ship_note.set.call_args_list]
	assert ("ship_queue_hand_over", 1) in [call.args for call in pickup_note.set.call_args_list]


class HandOverSite:
	"""Two orders with a pick sheet at the pickup point "Counter": SO-1's sheet DN-1 is packed and waits for hand-over
	(Ready for pickup), SO-2's is still being picked. Submitting a note is what makes the work Collected."""

	def __init__(self, frappe):
		self.frappe = frappe
		self.stages = {"SO-1": "Ready for pickup", "SO-2": "Picking"}
		self.notes = {"DN-1": mock.Mock(name="DN-1"), "DN-2": mock.Mock(name="DN-2")}
		self.sheet = {"SO-1": "DN-1", "SO-2": "DN-2"}
		for name, note in self.notes.items():
			note.submit.side_effect = lambda order=name: self.submitted(order)
		self.done = set()

	def submitted(self, note):
		self.done.add(note)

	def stage(self, name):
		return "Collected" if self.sheet[name] in self.done else self.stages[name]

	def get_all(self, doctype, **kwargs):
		filters = kwargs["filters"]
		if doctype == "Sales Order":
			return [
				Row(name=name, ship_priority=0, delivery_date="2026-10-20") for name in filters["name"][1]
			]
		if doctype == "Sales Order Item":
			return [Row(name=f"{filters['parent']}-line-1", fulfillment_point="Counter")]
		if doctype == "Delivery Note Item":
			order = filters["against_sales_order"]
			return [Row(parent=self.sheet[order], so_detail=f"{order}-line-1")]
		return list(filters["name"][1])


@pytest.fixture
def hand_over_site(site):
	frappe, _state = site
	handover = HandOverSite(frappe)
	frappe.get_all.side_effect = handover.get_all
	frappe.get_doc.side_effect = lambda doctype, name: handover.notes[name]
	with mock.patch.object(
		module,
		"refresh_works",
		side_effect=lambda name, part_shipments=None: {"Counter": handover.stage(name)},
	):
		yield handover


def test_hand_over_submits_the_pick_sheet_of_a_work_in_ready_for_pickup_and_the_work_is_collected(
	hand_over_site,
):
	result = module.hand_over(["SO-1"], "Counter")
	hand_over_site.notes["DN-1"].submit.assert_called_once_with()
	assert result["handed_over"] == [{"order": "SO-1", "stage": "Collected", "delivery_notes": ["DN-1"]}]


def test_hand_over_leaves_a_work_that_is_not_ready_for_pickup_alone(hand_over_site):
	result = module.hand_over(["SO-1", "SO-2"], "Counter")
	hand_over_site.notes["DN-2"].submit.assert_not_called()
	assert result["skipped"] == [{"order": "SO-2", "stage": "Picking", "reason": ""}]


def test_a_note_erpnext_refuses_is_rolled_back_and_the_work_is_not_collected(hand_over_site, site):
	frappe, _state = site
	hand_over_site.notes["DN-1"].submit.side_effect = Refused("Order SO-1 must be paid first")
	result = module.hand_over(["SO-1"], "Counter")
	assert result["failed"] == [{"order": "SO-1", "error": "Order SO-1 must be paid first"}]
	assert result["handed_over"] == []
	frappe.db.rollback.assert_called_once_with(save_point=module.SAVEPOINT)


@pytest.fixture
def reprint_site(site, erpnext):
	"""SO-1 is in Picking with its pick sheet DN-SO-1, SO-2 is in Ready, SO-3 is Shipped. Draft notes are named in
	`state["drafts"]`."""
	frappe, state = site
	selling, _reservation = erpnext
	selling.make_delivery_note.side_effect = lambda name, kwargs: delivery_note(name)
	state["stages"].update({"SO-1": "Picking", "SO-3": "Shipped"})
	state["drafts"] = {"SO-1": ["DN-SO-1"]}

	def get_all(doctype, **kwargs):
		filters = kwargs["filters"]
		if doctype == "Sales Order":
			return [row for row in state["orders"] if row.name in filters["name"][1]]
		if doctype == "Delivery Note Item":
			order = filters["against_sales_order"]
			return [Row(parent=note, so_detail=f"{order}-line-1") for note in state["drafts"].get(order, [])]
		if doctype == "Delivery Note":
			return list(filters["name"][1])
		return order_lines(kwargs)

	frappe.get_all.side_effect = get_all
	return frappe, state, selling


def test_a_picking_work_reprints_its_pick_sheet_and_a_ready_work_gets_a_new_one_in_queue_order(reprint_site):
	_frappe, _state, selling = reprint_site
	result = module.make_pick_sheets(["SO-1", "SO-2", "SO-3"])

	# SO-2 has priority, so it comes first; only SO-2 gets a new note.
	assert result["delivery_notes"] == ["DN-SO-2"]
	assert result["reprinted"] == ["DN-SO-1"]
	assert result["pick_sheets"] == [
		{"order": "SO-2", "delivery_note": "DN-SO-2", "reprint": False},
		{"order": "SO-1", "delivery_note": "DN-SO-1", "reprint": True},
	]
	assert [call.args[0] for call in selling.make_delivery_note.call_args_list] == ["SO-2"]
	assert result["skipped"] == [{"order": "SO-3", "stage": "Shipped", "reason": ""}]


def test_a_reprint_writes_nothing(reprint_site):
	frappe, _state, selling = reprint_site
	module.make_pick_sheets(["SO-1"])
	selling.make_delivery_note.assert_not_called()
	frappe.db.set_value.assert_not_called()
	frappe.db.savepoint.assert_not_called()


@pytest.mark.parametrize(
	("drafts", "reason"),
	[([], "no open pick sheet found"), (["DN-A", "DN-B"], "more than one open pick sheet")],
)
def test_a_picking_work_without_exactly_one_pick_sheet_is_skipped(reprint_site, drafts, reason):
	_frappe, state, _selling = reprint_site
	state["drafts"]["SO-1"] = drafts
	result = module.make_pick_sheets(["SO-1"])
	assert result["reprinted"] == []
	assert result["skipped"] == [{"order": "SO-1", "stage": "Picking", "reason": reason}]
