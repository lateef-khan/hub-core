# License: MIT
"""The `validate` hook of Quotation, Sales Order and Sales Invoice: when the document's tax table has a row on the
Tax Account, the tax service is asked and the row gets the amount (an Actual row). ERPNext's Tax Rule and tax
template decide whether the row is there; the totals stay ERPNext's.

The seam is the hook on a document. The tax service is replaced by a provider that answers a set amount, and the
site (settings, addresses, items) by what the hook reads from it (`site`, in conftest.py)."""

from types import SimpleNamespace

import pytest

from hub_erp.tax_service import estimate as module
from hub_erp.tax_service.__tests__.support import ADDRESS, Row, order
from hub_erp.tax_service.types.tax_service_error import TaxServiceError


def test_a_row_on_the_tax_account_gets_the_providers_tax_as_an_actual_amount(site):
	doc = order()

	module.set_tax(doc)

	row = doc.taxes[0]
	assert (row.charge_type, row.tax_amount) == ("Actual", 107.5)
	assert [call for call, _request in site.provider.asked] == ["estimate"]


def test_the_totals_are_worked_out_after_the_row_has_its_amount(site):
	doc = order()

	module.set_tax(doc)

	assert doc.recalculated_with == [
		("calculate_taxes_and_totals", [107.5]),
		("validate_all_documents_schedule", [107.5]),
	]


@pytest.mark.parametrize("doctype", ["Quotation", "Sales Invoice"])
def test_a_quotation_and_an_invoice_are_estimated_like_an_order(site, doctype):
	doc = order(doctype)

	module.set_tax(doc)

	assert doc.taxes[0].tax_amount == 107.5


def test_a_document_with_no_row_on_the_tax_account_is_left_alone_and_the_service_is_not_asked(site):
	doc = order(rows=[Row(charge_type="On Net Total", account_head="VAT - AC", tax_amount=5.0)])

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 5.0
	assert doc.recalculated_with == []


def test_with_the_service_turned_off_nothing_is_asked(site):
	site.saved["enabled"] = 0
	doc = order()

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 0.0


def test_an_exempt_customer_has_no_tax_and_the_service_is_not_asked(site):
	doc = order(customer="CUST-EXEMPT")
	site.frappe.db.get_value.side_effect = lambda doctype, name, field=None, *a, **kw: (
		1 if (doctype, name, field) == ("Customer", "CUST-EXEMPT", "exempt_from_sales_tax") else None
	)
	doc.taxes[0].tax_amount = 55.0

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 0.0
	assert doc.recalculated_with[0][1] == [0.0]


def test_a_document_ticked_exempt_has_no_tax_and_the_service_is_not_asked(site):
	doc = order(exempt_from_sales_tax=1)

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 0.0


def test_a_service_that_is_down_saves_the_document_with_the_tax_not_checked_mark(site):
	site.provider.error = TaxServiceError("The tax service did not answer in time.")
	doc = order("Quotation")

	module.set_tax(doc)

	assert doc.tax_not_checked == 1
	assert doc.taxes[0].tax_amount == 0.0
	assert "did not answer" in site.messages[0]


def test_a_service_that_is_down_keeps_the_tax_of_the_last_good_save(site):
	doc = order("Sales Order")
	module.set_tax(doc)
	site.provider.error = TaxServiceError("The tax service did not answer in time.")

	module.set_tax(doc)

	assert doc.tax_not_checked == 1
	assert doc.taxes[0].tax_amount == 107.5
	assert doc.recalculated_with[-1] == ("validate_all_documents_schedule", [107.5])


def test_a_document_with_no_shipping_address_is_saved_with_the_mark_and_the_service_is_not_asked(site):
	doc = order(shipping_address_name=None, customer_address=None)

	module.set_tax(doc)

	assert doc.tax_not_checked == 1
	assert site.provider.asked == []


def test_a_good_answer_takes_the_mark_off(site):
	doc = order(tax_not_checked=1)

	module.set_tax(doc)

	assert doc.tax_not_checked == 0


def test_a_credit_note_is_not_estimated(site):
	doc = order("Sales Invoice", is_return=1)

	module.set_tax(doc)

	assert site.provider.asked == []


def test_the_shipping_charge_is_sent_with_the_shipping_tax_groups_code(site):
	site.saved["shipping_tax_group"] = "Freight"
	site.frappe.get_all.side_effect = lambda doctype, **kw: {
		"Tax Group": [SimpleNamespace(name="Freight", tax_code="FR020100")]
	}.get(doctype, [])
	site.frappe.db.get_value.side_effect = lambda doctype, name, field=None, *a, **kw: {
		("Address", "ADDR"): ADDRESS,
		("Country", "United States"): "us",
		("Shipping Rule", "Ground"): "Freight Income",
	}.get((doctype, name))
	doc = order(shipping_rule="Ground")
	doc.taxes.append(Row(account_head="Freight Income", tax_amount=49.0))

	module.set_tax(doc)

	shipping = site.provider.asked[0][1].lines[-1]
	assert (shipping.number, shipping.amount, shipping.tax_code) == ("shipping", 49.0, "FR020100")


def test_a_mark_from_an_earlier_save_goes_when_the_row_on_the_tax_account_is_gone(site):
	doc = order(rows=[], tax_not_checked=1)

	module.set_tax(doc)

	assert doc.tax_not_checked == 0
	assert site.provider.asked == []
