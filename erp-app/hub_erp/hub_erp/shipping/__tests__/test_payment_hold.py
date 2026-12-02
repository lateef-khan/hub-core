# License: MIT
"""The order values are the ERP version 16's own Sales Order fields; the rule they meet is `stage.awaiting_payment`."""

from unittest import mock

import pytest

from hub_erp.shipping import payment_hold as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class Row(dict):
	__getattr__ = dict.get


class Note:
	def __init__(self, items, is_return=0, doctype="Delivery Note", update_stock=0):
		self.items, self.is_return, self.doctype, self.update_stock = items, is_return, doctype, update_stock

	def get(self, fieldname):
		return getattr(self, fieldname)


UNPAID = Row(
	docstatus=1,
	status="To Deliver and Bill",
	per_delivered=0,
	grand_total=120,
	rounded_total=120,
	payment_terms_template=None,
	advance_payment_status="Requested",
	advance_paid=0,
)


@pytest.fixture
def site():
	"""Orders by name; a missing name is an order that does not exist."""
	orders = {"SO-1": Row(UNPAID)}
	invoices = []
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch("hub_erp.shipping.orders.frappe") as orders_frappe,
		mock.patch("hub_erp.shipping.orders.flt", side_effect=lambda value=0: float(value or 0)),
	):
		frappe.throw.side_effect = Refused
		frappe.db.get_value.side_effect = lambda _doctype, name, *_args, **_kwargs: orders.get(name)
		orders_frappe.get_all.side_effect = lambda doctype, **_kwargs: (
			invoices if doctype == "Sales Invoice" else []
		)
		yield frappe, orders, invoices


def note(*orders, is_return=0):
	return Note([Row(item_code="BOLT", against_sales_order=name) for name in orders], is_return=is_return)


def invoice(*orders, update_stock=1, is_return=0):
	return Note(
		[Row(item_code="BOLT", sales_order=name) for name in orders],
		is_return=is_return,
		doctype="Sales Invoice",
		update_stock=update_stock,
	)


def test_a_delivery_note_for_an_unpaid_order_that_must_pay_first_is_refused(site):
	frappe, _orders, _invoices = site
	with pytest.raises(Refused):
		module.check_paid(note("SO-1", "SO-1"))
	message = frappe.throw.call_args.args[0]
	assert "SO-1" in message


@pytest.mark.parametrize(
	"paid",
	[
		{"advance_payment_status": "Fully Paid", "advance_paid": 120},
		# A card taken by phone and entered as a Payment Entry.
		{"advance_paid": 120},
		{"payment_terms_template": "Net 30"},
		{"grand_total": 0, "rounded_total": 0},
	],
)
def test_a_delivery_note_for_an_order_that_may_ship_is_let_through(site, paid):
	frappe, orders, _invoices = site
	orders["SO-1"].update(paid)
	module.check_paid(note("SO-1"))
	frappe.throw.assert_not_called()


def test_a_return_and_a_note_with_no_order_are_not_held(site):
	frappe, _orders, _invoices = site
	module.check_paid(note("SO-1", is_return=1))
	module.check_paid(note(None))
	frappe.throw.assert_not_called()


def test_a_sales_invoice_that_updates_stock_for_an_unpaid_order_is_refused(site):
	frappe, _orders, _invoices = site
	with pytest.raises(Refused):
		module.check_paid(invoice("SO-1"))
	assert "SO-1" in frappe.throw.call_args.args[0]


def test_a_sales_invoice_that_ships_nothing_or_is_a_return_is_not_held(site):
	frappe, _orders, _invoices = site
	module.check_paid(invoice("SO-1", update_stock=0))
	module.check_paid(invoice("SO-1", is_return=1))
	frappe.throw.assert_not_called()


def test_a_delivery_note_for_an_order_paid_on_its_invoice_is_let_through(site):
	frappe, _orders, invoices = site
	invoices.append(Row(name="SINV-1", grand_total=120, rounded_total=120, outstanding_amount=0))
	module.check_paid(note("SO-1"))
	frappe.throw.assert_not_called()
