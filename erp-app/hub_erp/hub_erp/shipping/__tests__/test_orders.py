# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import orders as module


class Row(dict):
	"""A row as Frappe returns it: a dict whose keys read as attributes too."""

	__getattr__ = dict.get


@pytest.fixture
def site():
	"""One submitted order, SO-1, with a stock line of 5 and a service line, and what was last stored on it."""
	state = {
		"order": Row(
			docstatus=1,
			status="To Deliver and Bill",
			per_delivered=0,
			delivery_date="2026-10-27",
			grand_total=0,
			rounded_total=0,
			payment_terms_template=None,
			advance_payment_status="Not Requested",
			advance_paid=0,
			ship_priority=0,
			ship_stage="",
			ship_queue_order="",
			last_shipped_on=None,
		),
		"lines": [
			Row(
				name="SO-1-line-1",
				item_code="BOLT",
				qty=5,
				stock_qty=5,
				delivered_qty=0,
				conversion_factor=1,
				stock_reserved_qty=5,
				fulfillment_point="Ship queue",
				fulfillment_stage="",
				fulfillment_shipped_on=None,
			),
			Row(
				name="SO-1-line-2",
				item_code="FITTING-SERVICE",
				qty=1,
				stock_qty=1,
				delivered_qty=0,
				conversion_factor=1,
				stock_reserved_qty=0,
				fulfillment_point="Ship queue",
				fulfillment_stage="",
				fulfillment_shipped_on=None,
			),
		],
		"draft": False,
		# The order lines on draft Delivery Notes.
		"drafts": [],
		# The draft Delivery Notes marked for hand-over (a Pickup point's pick sheets), and the stock units of each
		# order line scanned into its draft note.
		"hand_over_notes": [],
		"scanned": {},
		# Posting dates of submitted Delivery Notes of the order, each with every line of the order.
		"shipped_on": [],
		# Submitted Delivery Notes by name: their posting date and the order lines they ship.
		"notes": {},
		"types": {"Ship queue": "Ship", "Partner ships": "Partner", "Counter": "Pickup"},
		# Submitted Sales Invoices of the order.
		"invoices": [],
		# Sales Invoice Item rows, by invoice: the orders they bill.
		"invoice_orders": {},
		"part_shipments": False,
		# The company app's `hub_erp_partner_send` functions.
		"send_functions": [],
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "part_shipments_allowed", side_effect=lambda: state["part_shipments"]),
		mock.patch.object(module, "point_type", side_effect=lambda point: state["types"].get(point, "Ship")),
		mock.patch.object(module, "hook_functions", side_effect=lambda _key: state["send_functions"]),
		mock.patch.object(module, "run_soon") as run_soon,
	):
		state["run_soon"] = run_soon
		frappe.db.get_value.side_effect = lambda *_args, **_kwargs: state["order"]

		def notes():
			listed = {f"DN-{idx}": (date, None) for idx, date in enumerate(state["shipped_on"], 1)}
			return {**listed, **state["notes"]}

		def note_lines(kwargs):
			if kwargs["filters"]["docstatus"] == 0:
				stock_qty = {row.name: row.stock_qty for row in state["lines"]}
				return [
					Row(
						parent=f"DN-{line}",
						so_detail=line,
						item_code="BOLT",
						stock_qty=stock_qty[line],
						scanned_qty=state["scanned"].get(line, 0),
					)
					for line in state["drafts"]
				]
			return [
				Row(parent=note, so_detail=line)
				for note, (_date, lines) in notes().items()
				for line in (lines or [row.name for row in state["lines"]])
			]

		frappe.get_all.side_effect = lambda doctype, **kwargs: {
			"Sales Order Item": lambda: state["lines"],
			"Delivery Note Item": lambda: note_lines(kwargs),
			"Delivery Note": lambda: (
				state["hand_over_notes"]
				if kwargs.get("pluck")
				else [Row(name=note, posting_date=date) for note, (date, _lines) in notes().items()]
			),
			"Sales Invoice": lambda: state["invoices"],
			"Sales Invoice Item": lambda: [
				order
				for invoice in kwargs["filters"]["parent"][1]
				for order in state["invoice_orders"].get(invoice, [])
			],
		}[doctype]()
		frappe.db.exists.side_effect = lambda *_args, **_kwargs: state["draft"]
		frappe.get_cached_value.side_effect = lambda _doctype, code, _field: code == "BOLT"
		yield frappe, state


def stored(frappe):
	return frappe.db.set_value.call_args.args[2]


def stored_on_lines(frappe):
	"""What each line was given, by line name."""
	return {
		call.args[1]: call.args[2]
		for call in frappe.db.set_value.call_args_list
		if call.args[0] == "Sales Order Item"
	}


def lines_store(state, stage, shipped_on=None):
	for row in state["lines"]:
		row.update(fulfillment_stage=stage, fulfillment_shipped_on=shipped_on)


def test_an_order_with_its_stock_reserved_is_stored_as_ready_in_queue_order(site):
	# The service line has nothing reserved and holds nothing back: only stock lines are picked.
	frappe, _state = site
	assert module.refresh_order("SO-1") == "Ready"
	assert stored(frappe) == {
		"ship_stage": "Ready",
		"ship_queue_order": "1 2026-10-27 SO-1",
		"last_shipped_on": None,
	}


def test_a_short_line_stores_back_ordered(site):
	frappe, state = site
	state["lines"][0]["stock_reserved_qty"] = 3
	assert module.refresh_order("SO-1") == "Back ordered"
	assert stored(frappe)["ship_stage"] == "Back ordered"


def test_a_stage_that_did_not_change_is_not_written_again(site):
	frappe, state = site
	state["order"].update(ship_stage="Ready", ship_queue_order="1 2026-10-27 SO-1")
	lines_store(state, "Ready")
	module.refresh_order("SO-1")
	frappe.db.set_value.assert_not_called()


def test_a_priority_order_sorts_first(site):
	frappe, state = site
	state["order"]["ship_priority"] = 1
	module.refresh_order("SO-1")
	assert stored(frappe)["ship_queue_order"] == "0 2026-10-27 SO-1"


def test_a_cancelled_order_leaves_the_queue(site):
	frappe, state = site
	state["order"].update(
		docstatus=2, status="Cancelled", ship_stage="Ready", ship_queue_order="1 2026-10-27 SO-1"
	)
	assert module.refresh_order("SO-1") == ""
	assert stored(frappe) == {"ship_stage": "", "ship_queue_order": "", "last_shipped_on": None}


def test_a_shipped_order_stores_its_last_delivery_note_date(site):
	frappe, state = site
	state["order"]["per_delivered"] = 100
	state["shipped_on"] = ["2026-10-20"]
	assert module.refresh_order("SO-1") == "Shipped"
	assert stored(frappe)["last_shipped_on"] == "2026-10-20"


def test_an_edit_or_invoice_on_an_old_shipped_order_keeps_its_ship_date(site):
	# The Shipped tab counts 7 days from this date: a save that ships nothing must not move it.
	frappe, state = site
	state["order"].update(
		per_delivered=100,
		status="Completed",
		ship_stage="Shipped",
		ship_queue_order="1 2026-10-27 SO-1",
		last_shipped_on="2026-09-01",
	)
	state["shipped_on"] = ["2026-09-01"]
	lines_store(state, "Shipped", "2026-09-01")
	module.refresh_order("SO-1")
	frappe.db.set_value.assert_not_called()


def test_a_cancelled_delivery_note_moves_the_ship_date_back(site):
	frappe, state = site
	state["order"].update(
		per_delivered=50,
		ship_stage="Shipped",
		ship_queue_order="1 2026-10-27 SO-1",
		last_shipped_on="2026-10-28",
	)
	state["lines"][0].update(delivered_qty=2, stock_reserved_qty=3)
	state["shipped_on"] = ["2026-10-20"]
	module.refresh_order("SO-1")
	assert stored(frappe)["last_shipped_on"] == "2026-10-20"


def test_a_delivery_note_save_restages_the_orders_it_lost_too(site):
	_frappe, _state = site
	note = mock.Mock(items=[Row(against_sales_order="SO-1")])
	note.get.side_effect = lambda field: note.items
	note.get_doc_before_save.return_value.get.side_effect = lambda field: [
		Row(against_sales_order="SO-1"),
		Row(against_sales_order="SO-2"),
	]
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_delivery_note_change(note, "on_change")
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1", "SO-2"]


def test_a_reservation_restages_its_sales_order(site):
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_reservation_change(mock.Mock(voucher_type="Sales Order", voucher_no="SO-1"))
		module.on_reservation_change(mock.Mock(voucher_type="Work Order", voucher_no="WO-1"))
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1"]


def test_an_unpaid_order_that_must_pay_first_is_stored_as_awaiting_payment(site):
	frappe, state = site
	state["order"].update(grand_total=120)
	assert module.refresh_order("SO-1") == "Awaiting payment"
	assert stored(frappe)["ship_stage"] == "Awaiting payment"


def test_a_payment_entry_that_covers_the_total_moves_the_order_on(site):
	frappe, state = site
	state["order"].update(
		grand_total=120, advance_paid=120, ship_stage="Awaiting payment", ship_queue_order="1 2026-10-27 SO-1"
	)
	assert module.refresh_order("SO-1") == "Ready"
	assert stored(frappe)["ship_stage"] == "Ready"


def test_a_payment_terms_template_lets_the_order_ship_first(site):
	_frappe, state = site
	state["order"].update(grand_total=120, payment_terms_template="Net 30")
	assert module.refresh_order("SO-1") == "Ready"


def test_a_payment_entry_restages_the_orders_it_is_against(site):
	entry = mock.Mock(doctype="Payment Entry")
	entry.get.side_effect = lambda field: [
		Row(reference_doctype="Sales Order", reference_name="SO-1"),
		Row(reference_doctype="Sales Invoice", reference_name="SINV-1"),
		Row(reference_doctype="Sales Order", reference_name="SO-2"),
	]
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_payment_change(entry, "on_change")
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1", "SO-2"]


def test_a_payment_request_restages_its_sales_order_only(site):
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_payment_change(
			mock.Mock(doctype="Payment Request", reference_doctype="Sales Order", reference_name="SO-1")
		)
		module.on_payment_change(
			mock.Mock(doctype="Payment Request", reference_doctype="Sales Invoice", reference_name="SINV-1")
		)
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1"]


def test_an_order_whose_invoice_is_paid_in_full_is_stored_as_ready(site):
	frappe, state = site
	state["order"].update(grand_total=120, rounded_total=120)
	state["invoices"] = [Row(name="SINV-1", grand_total=120, rounded_total=120, outstanding_amount=0)]
	assert module.refresh_order("SO-1") == "Ready"
	assert stored(frappe)["ship_stage"] == "Ready"


def test_an_order_whose_invoice_still_owes_stays_awaiting_payment(site):
	_frappe, state = site
	state["order"].update(grand_total=120, rounded_total=120)
	state["invoices"] = [Row(name="SINV-1", grand_total=120, rounded_total=120, outstanding_amount=120)]
	assert module.refresh_order("SO-1") == "Awaiting payment"


def test_a_payment_against_an_invoice_restages_the_orders_it_bills(site):
	_frappe, state = site
	state["invoice_orders"] = {"SINV-1": ["SO-1", None]}
	entry = mock.Mock(doctype="Payment Entry")
	entry.get.side_effect = lambda field: [Row(reference_doctype="Sales Invoice", reference_name="SINV-1")]
	request = mock.Mock(doctype="Payment Request", reference_doctype="Sales Invoice", reference_name="SINV-1")
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_payment_change(entry, "on_change")
		module.on_payment_change(request, "on_change")
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1", "SO-1"]


def test_a_sales_invoice_restages_the_orders_of_its_lines(site):
	invoice = mock.Mock(doctype="Sales Invoice")
	invoice.get.side_effect = lambda field: [Row(sales_order="SO-1"), Row(sales_order=None)]
	with mock.patch.object(module, "refresh_order") as refresh_order:
		module.on_sales_invoice_change(invoice, "on_change")
	assert [call.args[0] for call in refresh_order.call_args_list] == ["SO-1"]


@pytest.fixture
def two_points(site):
	"""SO-1 with BOLT (reserved) on "Ship queue" and a second stock line, NUT (reserved), on the partner "Partner ships"."""
	frappe, state = site
	state["lines"].append(
		Row(
			name="SO-1-line-3",
			item_code="BOLT",
			qty=2,
			stock_qty=2,
			delivered_qty=0,
			conversion_factor=1,
			stock_reserved_qty=2,
			fulfillment_point="Partner ships",
			fulfillment_stage="",
			fulfillment_shipped_on=None,
		)
	)
	return frappe, state


def test_each_line_stores_the_stage_of_its_points_work(two_points):
	frappe, _state = two_points
	assert module.refresh_works("SO-1") == {"Ship queue": "Ready", "Partner ships": "With partner"}
	assert stored_on_lines(frappe) == {
		"SO-1-line-1": {"fulfillment_stage": "Ready", "fulfillment_shipped_on": None},
		"SO-1-line-2": {"fulfillment_stage": "Ready", "fulfillment_shipped_on": None},
		"SO-1-line-3": {"fulfillment_stage": "With partner", "fulfillment_shipped_on": None},
	}


def test_a_short_line_holds_back_only_its_own_points_work(two_points):
	frappe, state = two_points
	state["lines"][2]["stock_reserved_qty"] = 0
	assert module.refresh_works("SO-1") == {"Ship queue": "Ready", "Partner ships": "Back ordered"}
	# The order itself shows its least advanced work.
	assert stored(frappe)["ship_stage"] == "Back ordered"


def test_a_pick_sheet_of_one_points_lines_puts_only_that_work_in_picking(two_points):
	_frappe, state = two_points
	state["drafts"] = ["SO-1-line-1"]
	assert module.refresh_works("SO-1") == {"Ship queue": "Picking", "Partner ships": "With partner"}


def test_when_the_partner_ships_its_lines_only_its_work_is_shipped_with_that_date(two_points):
	frappe, state = two_points
	state["lines"][2]["delivered_qty"] = 2
	state["notes"] = {"DN-9": ("2026-11-02", ["SO-1-line-3"])}
	assert module.refresh_works("SO-1") == {"Ship queue": "Ready", "Partner ships": "Shipped"}
	assert stored_on_lines(frappe)["SO-1-line-3"] == {
		"fulfillment_stage": "Shipped",
		"fulfillment_shipped_on": "2026-11-02",
	}
	assert stored_on_lines(frappe)["SO-1-line-1"] == {
		"fulfillment_stage": "Ready",
		"fulfillment_shipped_on": None,
	}
	assert stored(frappe)["last_shipped_on"] == "2026-11-02"


def test_a_hold_holds_every_work_of_the_order(two_points):
	_frappe, state = two_points
	state["order"]["status"] = "On Hold"
	assert module.refresh_works("SO-1") == {"Ship queue": "On hold", "Partner ships": "On hold"}


def test_an_order_on_one_partner_point_is_with_partner(site):
	frappe, state = site
	for row in state["lines"]:
		row["fulfillment_point"] = "Partner ships"
	assert module.refresh_order("SO-1") == "With partner"
	assert stored(frappe)["ship_stage"] == "With partner"


def sent_jobs(state):
	"""The orders the partner send job was asked for."""
	return [call.args[1] for call in state["run_soon"].call_args_list if call.args[0] == module.SEND_JOB]


def test_a_partner_work_that_comes_to_with_partner_asks_the_send_job_for_the_order(two_points):
	_frappe, state = two_points
	state["send_functions"] = [print]
	module.refresh_works("SO-1")
	assert sent_jobs(state) == [["SO-1"]]


def test_a_partner_work_whose_lines_were_sent_does_not_ask_again(two_points):
	# A re-save or any later refresh of an order already sent.
	_frappe, state = two_points
	state["send_functions"] = [print]
	state["lines"][2]["fulfillment_sent_to"] = "Partner ships"
	module.refresh_works("SO-1")
	assert sent_jobs(state) == []


def test_a_partner_work_not_with_the_partner_yet_asks_nothing(two_points):
	_frappe, state = two_points
	state["send_functions"] = [print]
	state["lines"][2]["stock_reserved_qty"] = 0
	module.refresh_works("SO-1")
	assert sent_jobs(state) == []


def test_with_no_send_function_no_job_is_asked(two_points):
	_frappe, state = two_points
	module.refresh_works("SO-1")
	assert sent_jobs(state) == []


def test_ship_and_pickup_work_asks_nothing(ship_and_pickup):
	_frappe, state = ship_and_pickup
	state["send_functions"] = [print]
	module.refresh_works("SO-1")
	assert sent_jobs(state) == []


@pytest.fixture
def ship_and_pickup(two_points):
	"""SO-1 with BOLT (reserved) on "Ship queue" and a second BOLT line (2, reserved) on the pickup point "Counter"."""
	frappe, state = two_points
	state["lines"][2]["fulfillment_point"] = "Counter"
	return frappe, state


def test_a_mixed_order_stores_each_lines_own_stage_and_shows_the_least_advanced(ship_and_pickup):
	# Both works have a pick sheet. The Counter's is marked for hand-over and fully scanned; the Ship queue's is not.
	frappe, state = ship_and_pickup
	state["drafts"] = ["SO-1-line-1", "SO-1-line-3"]
	state["hand_over_notes"] = ["DN-SO-1-line-3"]
	state["scanned"] = {"SO-1-line-3": 2}
	assert module.refresh_works("SO-1") == {"Ship queue": "Picking", "Counter": "Ready for pickup"}
	assert stored_on_lines(frappe)["SO-1-line-1"]["fulfillment_stage"] == "Picking"
	assert stored_on_lines(frappe)["SO-1-line-3"]["fulfillment_stage"] == "Ready for pickup"
	assert stored(frappe)["ship_stage"] == "Picking"


def test_a_pickup_sheet_with_a_part_still_to_scan_is_picking(ship_and_pickup):
	_frappe, state = ship_and_pickup
	state["drafts"] = ["SO-1-line-3"]
	state["hand_over_notes"] = ["DN-SO-1-line-3"]
	state["scanned"] = {"SO-1-line-3": 1}
	assert module.refresh_works("SO-1")["Counter"] == "Picking"


def test_a_pickup_sheet_not_marked_for_hand_over_is_picking_even_when_scanned(ship_and_pickup):
	_frappe, state = ship_and_pickup
	state["drafts"] = ["SO-1-line-3"]
	state["scanned"] = {"SO-1-line-3": 2}
	assert module.refresh_works("SO-1")["Counter"] == "Picking"


def test_a_handed_over_pickup_is_collected_on_the_date_of_its_note(ship_and_pickup):
	frappe, state = ship_and_pickup
	state["lines"][2]["delivered_qty"] = 2
	state["notes"] = {"DN-9": ("2026-11-12", ["SO-1-line-3"])}
	assert module.refresh_works("SO-1") == {"Ship queue": "Ready", "Counter": "Collected"}
	assert stored_on_lines(frappe)["SO-1-line-3"] == {
		"fulfillment_stage": "Collected",
		"fulfillment_shipped_on": "2026-11-12",
	}
