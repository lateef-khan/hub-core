# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import billing as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value: float(value or 0)),
	):
		frappe.get_cached_value.return_value = "Warranty Expense - TC"
		yield frappe


class Record(SimpleNamespace):
	"""A document or a line as a hook sees it."""

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)


def row(**values):
	return Record(
		**{"given_under_warranty": 0, "rate": 0, "expense_account": "Cost of Goods Sold - TC", **values}
	)


def document(*rows):
	return Record(company="Test Company", items=list(rows))


def test_a_free_line_under_the_warranty_posts_its_cost_to_the_warranty_expense_account(site):
	free = row(given_under_warranty=1)
	paid = row(given_under_warranty=1, rate=60)
	plain = row()
	module.set_warranty_expense_account(document(free, paid, plain))
	assert free.expense_account == "Warranty Expense - TC"
	assert paid.expense_account == plain.expense_account == "Cost of Goods Sold - TC"


def test_without_a_warranty_expense_account_the_line_keeps_its_own_and_a_message_says_so(site):
	site.get_cached_value.return_value = None
	free = row(given_under_warranty=1)
	module.set_warranty_expense_account(document(free))
	assert free.expense_account == "Cost of Goods Sold - TC"
	site.msgprint.assert_called_once()


def test_a_document_with_no_free_line_is_left_alone(site):
	module.set_warranty_expense_account(document(row()))
	site.get_cached_value.assert_not_called()
	site.msgprint.assert_not_called()


def test_an_order_of_no_claim_tells_no_claim(site):
	module.on_order_update(Record())
	module.on_order_gone(Record())
	site.db.exists.assert_not_called()


def shipment(doctype="Delivery Note", is_return=0, update_stock=0, parts=("WCP-1",)):
	return Record(
		doctype=doctype,
		name="DN-1" if doctype == "Delivery Note" else "SI-1",
		is_return=is_return,
		update_stock=update_stock,
		items=[Record(warranty_claim_part=part) for part in parts] + [Record(warranty_claim_part=None)],
	)


def order_line(site, qty, delivered):
	"""Each part row is on the order line `SOI-1`, of `qty`, with `delivered` delivered."""
	site.db.get_value.side_effect = lambda doctype, name, field: (
		"SOI-1" if doctype == "Warranty Claim Part" else (qty, delivered)
	)


def test_a_delivery_note_that_ships_the_last_of_a_parts_line_is_written_on_the_part(site):
	order_line(site, 2, 2)
	module.on_shipment_submit(shipment())
	site.db.set_value.assert_called_once_with(
		"Warranty Claim Part",
		"WCP-1",
		{"delivery_doctype": "Delivery Note", "delivery_name": "DN-1"},
		update_modified=False,
	)


def test_a_part_that_is_only_partly_delivered_is_not_shipped_yet(site):
	order_line(site, 2, 1)
	module.on_shipment_submit(shipment())
	site.db.set_value.assert_not_called()


def test_a_sales_invoice_that_updates_stock_ships_the_part_too(site):
	order_line(site, 1, 1)
	module.on_shipment_submit(shipment("Sales Invoice", update_stock=1))
	assert site.db.set_value.call_args.args[2] == {
		"delivery_doctype": "Sales Invoice",
		"delivery_name": "SI-1",
	}


@pytest.mark.parametrize(
	"doc",
	[shipment(is_return=1), shipment("Sales Invoice", update_stock=0), shipment("Sales Invoice", 1, 1)],
	ids=["return delivery note", "invoice that moves no stock", "return invoice"],
)
def test_a_return_or_an_invoice_that_moves_no_stock_ships_nothing(site, doc):
	order_line(site, 1, 1)
	module.on_shipment_submit(doc)
	site.db.set_value.assert_not_called()


def test_cancelling_a_shipment_takes_the_shipped_mark_off_a_line_no_longer_all_delivered(site):
	order_line(site, 2, 1)
	module.on_shipment_gone(shipment())
	site.db.set_value.assert_called_once_with(
		"Warranty Claim Part",
		"WCP-1",
		{"delivery_doctype": None, "delivery_name": None},
		update_modified=False,
	)


def test_cancelling_one_shipment_of_a_line_still_all_delivered_keeps_the_mark(site):
	order_line(site, 2, 2)
	module.on_shipment_gone(shipment())
	site.db.set_value.assert_not_called()
