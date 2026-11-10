# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import exclusions, orders as module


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
			Row(item_code="BOLT", stock_qty=5, delivered_qty=0, conversion_factor=1, stock_reserved_qty=5),
			Row(
				item_code="FITTING-SERVICE",
				stock_qty=1,
				delivered_qty=0,
				conversion_factor=1,
				stock_reserved_qty=0,
			),
		],
		"draft": False,
		# Posting dates of submitted Delivery Notes of the order, latest first.
		"shipped_on": [],
		# Submitted Sales Invoices of the order.
		"invoices": [],
		# Sales Invoice Item rows, by invoice: the orders they bill.
		"invoice_orders": {},
		"part_shipments": False,
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "part_shipments_allowed", side_effect=lambda: state["part_shipments"]),
	):
		frappe.db.get_value.side_effect = lambda *_args, **_kwargs: state["order"]
		frappe.get_all.side_effect = lambda doctype, **kwargs: {
			"Sales Order Item": lambda: state["lines"],
			"Sales Invoice": lambda: state["invoices"],
			"Sales Invoice Item": lambda: [
				order
				for invoice in kwargs["filters"]["parent"][1]
				for order in state["invoice_orders"].get(invoice, [])
			],
		}.get(doctype, lambda: state["shipped_on"])()
		frappe.db.exists.side_effect = lambda *_args, **_kwargs: state["draft"]
		frappe.get_cached_value.side_effect = lambda _doctype, code, _field: code == "BOLT"
		yield frappe, state


def stored(frappe):
	return frappe.db.set_value.call_args.args[2]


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


def leave_out(rules):
	return mock.patch.object(exclusions, "hook_functions", return_value=rules)


@pytest.mark.parametrize(
	("changes", "lines"),
	[
		({"status": "To Deliver and Bill"}, {}),
		({"status": "On Hold"}, {}),
		({"grand_total": 120}, {}),
		({}, {"stock_reserved_qty": 3}),
		({"per_delivered": 100}, {"delivered_qty": 5}),
	],
	ids=["ready", "on hold", "awaiting payment", "back ordered", "shipped"],
)
def test_an_excluded_order_is_stored_out_of_the_queue_at_every_stage(site, changes, lines):
	frappe, state = site
	state["order"].update(changes)
	state["lines"][0].update(lines)
	state["order"].update(ship_stage="X", ship_queue_order="1 2026-10-27 SO-1")
	with leave_out([lambda name, state: True]):
		assert module.refresh_order("SO-1") == ""
	assert stored(frappe) == {"ship_stage": "", "ship_queue_order": "", "last_shipped_on": None}


def test_an_excluded_picking_order_is_stored_out_of_the_queue(site):
	frappe, state = site
	state["draft"] = True
	state["order"].update(ship_stage="Picking", ship_queue_order="1 2026-10-27 SO-1")
	with leave_out([lambda name, state: True]):
		assert module.refresh_order("SO-1") == ""
	assert stored(frappe)["ship_stage"] == ""


def test_an_order_no_function_excludes_keeps_its_stage(site):
	frappe, _state = site
	with leave_out([lambda name, state: False]):
		assert module.refresh_order("SO-1") == "Ready"
	assert stored(frappe)["ship_stage"] == "Ready"


def test_a_function_gets_the_order_name_and_the_state_the_stage_reads(site):
	_frappe, _state = site
	rule = mock.Mock(return_value=False)
	with leave_out([rule]):
		module.refresh_order("SO-1")
	name, state = rule.call_args.args
	assert name == "SO-1"
	assert (state.docstatus, state.status, len(state.lines)) == (1, "To Deliver and Bill", 1)
