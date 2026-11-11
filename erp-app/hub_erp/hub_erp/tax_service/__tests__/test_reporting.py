# License: MIT
"""A Sales Invoice and the tax service. A document the service could not price cannot be submitted. With "Report
sales to the tax service" on, a submitted invoice is committed, a cancelled one is voided and a credit note is
refunded. With it off (the default), the service is only asked for estimates."""

import pytest

from hub_erp.tax_service import reporting as module
from hub_erp.tax_service.__tests__.support import BETA_TAX_ACCOUNT, Row, Thrown, company_row, order
from hub_erp.tax_service.types.tax_service_error import TaxServiceError


def invoice(**fields):
	return order("Sales Invoice", name="ACC-SINV-1", posting_date="2026-11-07", **fields)


def calls(site):
	return [call for call, _argument in site.provider.asked]


@pytest.mark.parametrize("doctype", ["Sales Order", "Sales Invoice"])
def test_an_order_or_invoice_the_service_could_not_price_cannot_be_submitted(site, doctype):
	doc = order(doctype, tax_not_checked=1)

	with pytest.raises(Thrown, match="not checked"):
		module.check_submit(doc)


def test_an_invoice_with_its_tax_checked_can_be_submitted(site):
	module.check_submit(invoice())


def test_a_mark_on_an_invoice_with_no_row_on_the_tax_account_does_not_block_it(site):
	module.check_submit(invoice(tax_not_checked=1, rows=[]))


def test_with_report_sales_on_a_submitted_invoice_is_committed_under_its_name(site):
	site.row.report_sales = 1
	doc = invoice()

	module.report_submit(doc)

	assert calls(site) == ["commit"]
	assert site.provider.asked[0][1].document_code == "ACC-SINV-1"


def test_with_report_sales_off_nothing_is_committed(site):
	module.report_submit(invoice())

	assert site.provider.asked == []


def test_with_the_service_turned_off_nothing_is_committed_even_with_report_sales_on(site):
	site.row.report_sales = 1
	site.row.enabled = 0

	module.report_submit(invoice())

	assert site.provider.asked == []


def test_a_credit_note_is_refunded_and_names_the_invoice_it_gives_back(site):
	site.row.report_sales = 1
	doc = invoice(is_return=1, return_against="ACC-SINV-0")

	module.report_submit(doc)

	assert calls(site) == ["refund"]
	assert site.provider.asked[0][1].original_code == "ACC-SINV-0"


def test_an_invoice_with_no_row_on_the_tax_account_is_not_reported(site):
	site.row.report_sales = 1

	module.report_submit(
		invoice(rows=[Row(charge_type="On Net Total", account_head="VAT - AC", tax_amount=1)])
	)

	assert site.provider.asked == []


def test_an_exempt_invoice_is_not_reported(site):
	site.row.report_sales = 1

	module.report_submit(invoice(exempt_from_sales_tax=1))

	assert site.provider.asked == []


def test_a_commit_the_service_refuses_stops_the_submit_with_its_message(site):
	site.row.report_sales = 1
	site.provider.error = TaxServiceError("The tax service refused the call (400): Bad address.")

	with pytest.raises(Thrown, match="Bad address"):
		module.report_submit(invoice())


def test_with_report_sales_on_a_cancelled_invoice_is_voided_under_its_name(site):
	site.row.report_sales = 1

	module.report_cancel(invoice())

	assert site.provider.asked == [("void", ("ACC-SINV-1", False))]


def test_a_cancelled_credit_note_is_voided_as_a_return(site):
	site.row.report_sales = 1

	module.report_cancel(
		order("Sales Invoice", name="ACC-SINV-1-1", is_return=1, return_against="ACC-SINV-1")
	)

	assert site.provider.asked == [("void", ("ACC-SINV-1-1", True))]


def test_with_report_sales_off_a_cancelled_invoice_is_not_voided(site):
	module.report_cancel(invoice())

	assert site.provider.asked == []


def test_a_void_the_service_refuses_stops_the_cancel(site):
	site.row.report_sales = 1
	site.provider.error = TaxServiceError("The tax service did not answer in time.")

	with pytest.raises(Thrown, match="did not answer"):
		module.report_cancel(invoice())


def test_a_sale_is_reported_under_the_company_code_of_the_invoices_company(site):
	site.row.report_sales = 1
	site.saved["companies"].append(company_row("Beta", BETA_TAX_ACCOUNT, report_sales=1, company_code="BETA"))
	doc = invoice(
		company="Beta",
		rows=[
			Row(charge_type="Actual", account_head=BETA_TAX_ACCOUNT, description="Sales tax", tax_amount=5.0)
		],
	)

	module.report_submit(doc)
	module.report_cancel(doc)

	assert [credentials.company_code for credentials in site.provider.built_with] == ["BETA", "BETA"]


def test_report_sales_is_the_choice_of_each_company(site):
	site.row.report_sales = 1
	site.saved["companies"].append(company_row("Beta", BETA_TAX_ACCOUNT, report_sales=0))
	beta = invoice(
		company="Beta",
		rows=[
			Row(charge_type="Actual", account_head=BETA_TAX_ACCOUNT, description="Sales tax", tax_amount=5.0)
		],
	)

	module.report_submit(beta)
	module.report_submit(invoice())

	assert [(call, argument.document_code) for call, argument in site.provider.asked] == [
		("commit", "ACC-SINV-1")
	]


def test_the_mark_of_a_company_with_no_row_does_not_block_its_submit(site):
	module.check_submit(invoice(company="Beta", tax_not_checked=1))
