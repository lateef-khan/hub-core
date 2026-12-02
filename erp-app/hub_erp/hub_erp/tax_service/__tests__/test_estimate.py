# License: MIT
"""The `validate` hook of Quotation, Sales Order and Sales Invoice: when the document's tax table has a row on the
Tax Account, the tax service is asked and the row gets the amount (an Actual row). The ERP's Tax Rule and tax
template decide whether the row is there; the totals stay the ERP's.

The seam is the hook on a document. The tax service is replaced by a provider that answers a set amount, and the
site (settings, addresses, items) by what the hook reads from it (`site`, in conftest.py)."""

from types import SimpleNamespace

import pytest

from hub_erp.tax_service import estimate as module
from hub_erp.tax_service.__tests__.support import ADDRESS, BETA_TAX_ACCOUNT, Row, company_row, order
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
	site.row.enabled = 0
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


def credit_note():
	"""A credit note for one of the two treadmills of an invoice taxed 160. The ERP copies the invoice's Actual row,
	so the row holds all of the invoice's tax, given back."""
	doc = order("Sales Invoice", name="ACC-SINV-1-1", is_return=1, return_against="ACC-SINV-1")
	doc.items = [Row(item_code="TM-100", item_name="Treadmill", qty=-1, net_amount=-1000.0, idx=1)]
	doc.taxes[0].tax_amount = -160.0
	return doc


def test_a_credit_note_gives_back_the_tax_of_its_returned_lines_only(site):
	site.provider.tax = -80.0
	doc = credit_note()

	module.set_tax(doc)

	(call, request) = site.provider.asked[0]
	assert (call, request.is_return, request.original_code) == ("estimate", True, "ACC-SINV-1")
	assert [(line.quantity, line.amount) for line in request.lines] == [(1, -1000.0)]
	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (-80.0, 0)


def test_a_credit_note_the_service_could_not_price_keeps_its_row_and_gets_the_mark(site):
	site.provider.error = TaxServiceError("The tax service did not answer in time.")
	doc = credit_note()

	module.set_tax(doc)

	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (-160.0, 1)


UPDATE_ITEMS = {"ignore_validate_update_after_submit": True}


def submitted_order_with_a_part_added():
	"""A service order submitted with tax 8.00 on 100.00, then 'Update Items' adds a 400.00 part."""
	before = order(docstatus=1)
	before.items = [Row(item_code="SVC-1", item_name="Service", qty=1, net_amount=100.0, idx=1)]
	before.taxes[0].tax_amount = 8.0
	doc = order(docstatus=1, before=before, flags=UPDATE_ITEMS)
	doc.items = before.items + [Row(item_code="PART-1", item_name="Part", qty=1, net_amount=400.0, idx=2)]
	doc.taxes[0].tax_amount = 8.0
	return doc


def test_update_items_on_a_submitted_order_asks_for_the_tax_of_the_new_lines(site):
	site.provider.tax = 40.0
	doc = submitted_order_with_a_part_added()

	module.update_tax(doc)

	(_call, request) = site.provider.asked[0]
	assert [line.amount for line in request.lines] == [100.0, 400.0]
	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (40.0, 0)


def test_update_items_with_the_service_down_keeps_the_last_tax_and_gets_the_mark(site):
	site.provider.error = TaxServiceError("The tax service did not answer in time.")
	doc = submitted_order_with_a_part_added()

	module.update_tax(doc)

	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (8.0, 1)


def test_update_items_with_the_lines_as_they_were_is_not_asked_again(site):
	doc = order(docstatus=1, before=order(docstatus=1), flags=UPDATE_ITEMS)

	module.update_tax(doc)

	assert site.provider.asked == []


def test_update_items_with_the_lines_as_they_were_clears_the_mark_once_the_service_answers(site):
	site.provider.tax = 40.0
	before = order(docstatus=1, tax_not_checked=1)
	doc = order(docstatus=1, before=before, tax_not_checked=1, flags=UPDATE_ITEMS)

	module.update_tax(doc)

	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (40.0, 0)


def test_any_other_save_of_a_submitted_order_asks_nothing(site):
	doc = submitted_order_with_a_part_added()
	doc.flags = Row()

	module.update_tax(doc)

	assert site.provider.asked == []
	assert (doc.taxes[0].tax_amount, doc.tax_not_checked) == (8.0, 0)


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


def test_a_document_is_priced_with_the_credentials_and_tax_account_of_its_own_company(site):
	site.saved["companies"].append(
		company_row(
			"Beta",
			BETA_TAX_ACCOUNT,
			account_id="2",
			license_key="beta-key",
			company_code="BETA",
			environment="Production",
		)
	)
	doc = order(
		company="Beta",
		rows=[
			Row(charge_type="Actual", account_head=BETA_TAX_ACCOUNT, description="Sales tax", tax_amount=0.0)
		],
	)

	module.set_tax(doc)

	assert doc.taxes[0].tax_amount == 107.5
	[credentials] = site.provider.built_with
	assert (
		credentials.account_id,
		credentials.license_key,
		credentials.company_code,
		credentials.environment,
	) == (
		"2",
		"beta-key",
		"BETA",
		"Production",
	)


def test_a_document_with_a_row_on_the_tax_account_of_another_company_is_left_alone(site):
	site.saved["companies"].append(company_row("Beta", BETA_TAX_ACCOUNT))
	doc = order(company="Beta")

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 0.0


def test_a_document_of_a_company_with_no_row_is_left_alone_while_another_company_is_priced(site):
	doc = order(company="Beta")

	module.set_tax(doc)

	assert site.provider.asked == []
	assert doc.taxes[0].tax_amount == 0.0
	assert doc.recalculated_with == []


def test_a_company_whose_row_is_off_is_left_alone_while_another_company_is_priced(site):
	site.row.enabled = 0
	site.saved["companies"].append(company_row("Beta", BETA_TAX_ACCOUNT))
	acme = order()
	beta = order(
		company="Beta",
		rows=[
			Row(charge_type="Actual", account_head=BETA_TAX_ACCOUNT, description="Sales tax", tax_amount=0.0)
		],
	)

	module.set_tax(acme)
	module.set_tax(beta)

	assert (acme.taxes[0].tax_amount, beta.taxes[0].tax_amount) == (0.0, 107.5)
