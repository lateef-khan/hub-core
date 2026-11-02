# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import auto_reserve as module


class Row(dict):
	__getattr__ = dict.get


class Refused(Exception):
	"""Stands in for an error ERPNext raises when it refuses a reservation."""


@pytest.fixture
def frappe():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(
			module, "get_link_to_form", side_effect=lambda doctype, name: f"<{doctype} {name}>"
		),
	):
		frappe.flags = {}
		frappe.db.get_single_value.return_value = 1
		yield frappe


def entry(qty, voucher_type="Purchase Receipt", voucher_no="PR-1", **fields):
	return Row(actual_qty=qty, voucher_type=voucher_type, voucher_no=voucher_no, is_cancelled=0, **fields)


def test_stock_that_comes_in_queues_one_job_for_its_document(frappe):
	# A document writes an entry per line; the job reads them all.
	module.on_stock_added(entry(5))
	module.on_stock_added(entry(3))
	frappe.enqueue.assert_called_once_with(
		"hub_erp.shipping.auto_reserve.reserve_after_stock_added",
		queue="long",
		enqueue_after_commit=True,
		voucher_type="Purchase Receipt",
		voucher_no="PR-1",
	)


def test_each_document_gets_its_own_job(frappe):
	module.on_stock_added(entry(5, "Purchase Receipt", "PR-1"))
	module.on_stock_added(entry(5, "Stock Entry", "STE-1"))
	assert frappe.enqueue.call_count == 2


def test_the_entry_a_cancelled_delivery_note_makes_counts(frappe):
	module.on_stock_added(entry(2, "Delivery Note", "DN-1"))
	assert frappe.enqueue.call_args.kwargs["voucher_no"] == "DN-1"


def test_stock_that_goes_out_queues_nothing(frappe):
	module.on_stock_added(entry(-5))
	frappe.enqueue.assert_not_called()


def test_nothing_is_queued_while_auto_reserve_stock_is_off(frappe):
	frappe.db.get_single_value.return_value = 0
	module.on_stock_added(entry(5))
	module.on_stock_added(entry(3))
	frappe.enqueue.assert_not_called()
	# A document with many lines reads the setting once.
	frappe.db.get_single_value.assert_called_once_with("Stock Settings", "auto_reserve_stock")


def reco_entry(actual_qty, balance, is_cancelled=0, bundle=None):
	"""A Stock Reconciliation entry of BOLT in Bin A, line SRI-1 of SR-1, with what ERPNext 16 writes on it.

	With no batch or serial number: on submit `actual_qty` 0 and the new balance. On cancel the old balance, and
	`actual_qty` +old balance, or -the line's quantity when the old balance was 0.
	"""
	return Row(
		actual_qty=actual_qty,
		qty_after_transaction=balance,
		voucher_type="Stock Reconciliation",
		voucher_no="SR-1",
		voucher_detail_no="SRI-1",
		serial_and_batch_bundle=bundle,
		item_code="BOLT",
		warehouse="Bin A",
		is_cancelled=is_cancelled,
		posting_datetime="2026-11-02 09:00:00",
	)


@pytest.mark.parametrize(
	("balance", "balance_before", "added"),
	[
		# Submitted: Bin A held 0 BOLT and the reconciliation sets 10.
		(10, 0.0, 10),
		# Submitted: Bin A held 12 BOLT and the reconciliation sets 10.
		(10, 12.0, -2),
		# Cancelled: the reconciliation had set 3 and the cancel puts back the old 10.
		(10, 3.0, 7),
		# Cancelled: the reconciliation had set 10 and the cancel puts back the old 3.
		(3, 10.0, -7),
	],
)
def test_a_reconciliation_adds_the_rise_over_the_balance_before_it(balance, balance_before, added):
	assert module.reco_rise(balance, balance_before) == added


def test_a_reconciliation_that_raises_the_balance_queues_the_job(frappe):
	frappe.get_all.return_value = [Row(qty_after_transaction=0)]
	module.on_stock_added(reco_entry(0, 10))
	assert frappe.enqueue.call_args.kwargs["voucher_no"] == "SR-1"
	# The balance before is the latest earlier entry of another document, as ERPNext's get_previous_sle reads it.
	kwargs = frappe.get_all.call_args.kwargs
	assert ["voucher_no", "!=", "SR-1"] in kwargs["filters"]
	assert ["is_cancelled", "=", 0] in kwargs["filters"]
	assert kwargs["order_by"] == "posting_datetime desc, creation desc"


def test_a_first_reconciliation_counts_its_whole_balance(frappe):
	frappe.get_all.return_value = []
	module.on_stock_added(reco_entry(0, 10))
	frappe.enqueue.assert_called_once()


def test_a_reconciliation_that_lowers_the_balance_queues_nothing(frappe):
	frappe.get_all.return_value = [Row(qty_after_transaction=12)]
	module.on_stock_added(reco_entry(0, 10))
	frappe.enqueue.assert_not_called()


def test_cancelling_a_reconciliation_that_lowered_the_balance_queues_the_job(frappe):
	# Bin A held 10 and SR-1 set 3: the cancel puts back 10.
	frappe.db.get_value.return_value = 3
	module.on_stock_added(reco_entry(10, 10, is_cancelled=1))
	frappe.enqueue.assert_called_once()
	frappe.db.get_value.assert_called_once_with("Stock Reconciliation Item", "SRI-1", "qty")


def test_cancelling_a_reconciliation_that_raised_the_balance_queues_nothing(frappe):
	# Bin A held 3 and SR-1 set 10: the cancel takes it back to 3, though its actual_qty is +3.
	frappe.db.get_value.return_value = 10
	module.on_stock_added(reco_entry(3, 3, is_cancelled=1))
	frappe.enqueue.assert_not_called()


def test_cancelling_a_reconciliation_from_an_empty_bin_queues_nothing(frappe):
	# Bin A held 0 and SR-1 set 10: the cancel takes it back to 0.
	frappe.db.get_value.return_value = 10
	module.on_stock_added(reco_entry(-10, 0, is_cancelled=1))
	frappe.enqueue.assert_not_called()


@pytest.mark.parametrize(("actual_qty", "queued"), [(4, True), (-4, False)])
def test_a_reconciliation_with_a_batch_or_serial_bundle_counts_its_actual_qty(frappe, actual_qty, queued):
	module.on_stock_added(reco_entry(actual_qty, 10, bundle="SABB-1"))
	assert frappe.enqueue.called is queued
	frappe.get_all.assert_not_called()


def test_the_job_finds_the_stock_a_reconciliation_added(frappe):
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[reco_entry(0, 10)] if "voucher_type" in kwargs["filters"] else [Row(qty_after_transaction=0)]
	)
	assert module.stock_added("Stock Reconciliation", "SR-1") == {("BOLT", "Bin A")}


def test_the_job_finds_the_stock_the_cancel_of_a_reconciliation_put_back(frappe):
	# Bin A held 10 and SR-1 set 3. After the cancel both entries are cancelled: the submit one keeps 3 with
	# actual_qty 0, and the cancel one puts back 10.
	frappe.get_all.return_value = [reco_entry(0, 3, is_cancelled=1), reco_entry(10, 10, is_cancelled=1)]
	frappe.db.get_value.return_value = 3
	assert module.stock_added("Stock Reconciliation", "SR-1") == {("BOLT", "Bin A")}


@pytest.fixture
def job(frappe):
	"""A Purchase Receipt that added 5 BOLT to Bin A. SO-1, SO-2 and SO-3 are waiting, in that queue order."""
	frappe.get_all.side_effect = lambda doctype, **kwargs: (
		[Row(item_code="BOLT", warehouse="Bin A", actual_qty=5, voucher_type="Purchase Receipt")]
		if doctype == "Stock Ledger Entry"
		else ["SO-3", "SO-1", "SO-1", "SO-2"]
	)
	state = {"outcomes": {}}
	with (
		mock.patch.object(module, "in_queue_order", side_effect=lambda names: sorted(names)),
		mock.patch.object(module, "fill_whole_orders_first", return_value=True),
		mock.patch.object(module, "part_shipments_allowed", return_value=False),
		mock.patch.object(
			module,
			"reserve_order",
			side_effect=lambda name, ptype, whole, part, wanted: state["outcomes"].get(
				name, ("reserved", {"order": name, "stage": "Ready"})
			),
		) as reserve_order,
	):
		yield frappe, reserve_order, state


def test_the_job_reserves_each_waiting_order_in_queue_order_as_the_system(job):
	frappe, reserve_order, _state = job
	result = module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert result == {"reserved": ["SO-1", "SO-2", "SO-3"], "failed": []}
	frappe.set_user.assert_called_once_with("Administrator")
	# No permission is asked, and only the stock the document added is looked at.
	assert [call.args for call in reserve_order.call_args_list] == [
		("SO-1", None, True, False, {("BOLT", "Bin A")}),
		("SO-2", None, True, False, {("BOLT", "Bin A")}),
		("SO-3", None, True, False, {("BOLT", "Bin A")}),
	]


def test_the_job_looks_for_back_ordered_orders_with_a_line_for_the_stock(job):
	frappe, _reserve_order, _state = job
	module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	filters = frappe.get_all.call_args_list[-1].kwargs["filters"]
	assert ["ship_stage", "in", ["Back ordered"]] in filters
	assert ["Sales Order Item", "item_code", "in", ["BOLT"]] in filters
	assert ["Sales Order Item", "warehouse", "in", ["Bin A"]] in filters


def test_with_part_shipments_a_partly_reserved_order_is_a_candidate_too(job):
	frappe, _reserve_order, _state = job
	with mock.patch.object(module, "part_shipments_allowed", return_value=True):
		module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	filters = frappe.get_all.call_args_list[-1].kwargs["filters"]
	assert ["ship_stage", "in", ["Back ordered", "Ready"]] in filters


def test_the_ship_queue_choices_apply_as_they_do_for_the_button(job):
	_frappe, reserve_order, _state = job
	with (
		mock.patch.object(module, "fill_whole_orders_first", return_value=False),
		mock.patch.object(module, "part_shipments_allowed", return_value=True),
	):
		module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert reserve_order.call_args.args[2:4] == (False, True)


def test_a_reserved_order_gets_a_comment_that_names_the_receipt(job):
	frappe, _reserve_order, _state = job
	module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	order = frappe.get_doc.return_value
	frappe.get_doc.assert_any_call("Sales Order", "SO-1")
	order.add_comment.assert_called_with("Info", "Stock reserved after <Purchase Receipt PR-1> added stock.")


def test_a_skipped_order_gets_no_comment(job):
	frappe, _reserve_order, state = job
	state["outcomes"] = {
		name: ("skipped", {"order": name, "stage": "Back ordered", "reason": "not enough free stock"})
		for name in ("SO-1", "SO-2", "SO-3")
	}
	result = module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert result == {"reserved": [], "failed": []}
	frappe.get_doc.assert_not_called()


def test_an_order_erpnext_refuses_goes_to_the_error_log_and_the_others_go_on(job):
	frappe, _reserve_order, state = job
	state["outcomes"] = {"SO-1": ("failed", {"order": "SO-1", "error": "SO-1 is out of date"})}
	result = module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert result == {"reserved": ["SO-2", "SO-3"], "failed": ["SO-1"]}
	frappe.log_error.assert_called_once_with(
		title="Auto reserve stock failed for SO-1 after Purchase Receipt PR-1",
		message="SO-1 is out of date",
		reference_doctype="Sales Order",
		reference_name="SO-1",
	)


def test_an_order_that_crashes_is_rolled_back_and_logged_and_the_others_go_on(job):
	frappe, reserve_order, _state = job
	frappe.get_traceback.return_value = "Traceback: boom"
	original = reserve_order.side_effect

	def crash_on_second(name, *args):
		if name == "SO-2":
			raise Refused("boom")
		return original(name, *args)

	reserve_order.side_effect = crash_on_second
	result = module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert result == {"reserved": ["SO-1", "SO-3"], "failed": ["SO-2"]}
	frappe.db.rollback.assert_called_once_with()
	assert frappe.log_error.call_args.kwargs["message"] == "Traceback: boom"


def test_each_order_is_committed_so_a_later_failure_keeps_it(job):
	frappe, _reserve_order, _state = job
	calls = []
	frappe.db.commit.side_effect = lambda: calls.append("commit")
	frappe.db.rollback.side_effect = lambda: calls.append("rollback")
	frappe.get_doc.return_value.add_comment.side_effect = lambda *args: calls.append("comment")
	module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert calls == ["comment", "commit"] * 3


def test_an_order_whose_comment_fails_is_logged_and_the_others_go_on(job):
	frappe, _reserve_order, _state = job
	frappe.get_traceback.return_value = "Traceback: comment"
	frappe.get_doc.return_value.add_comment.side_effect = [None, Refused("no comment"), None]
	result = module.reserve_after_stock_added("Purchase Receipt", "PR-1")
	assert result == {"reserved": ["SO-1", "SO-3"], "failed": ["SO-2"]}
	assert frappe.log_error.call_args.kwargs["reference_name"] == "SO-2"


def test_the_job_does_nothing_when_auto_reserve_stock_was_turned_off_meanwhile(job):
	frappe, reserve_order, _state = job
	frappe.db.get_single_value.return_value = 0
	assert module.reserve_after_stock_added("Purchase Receipt", "PR-1") == {"reserved": [], "failed": []}
	reserve_order.assert_not_called()
	frappe.set_user.assert_not_called()
