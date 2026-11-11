# License: MIT
"""The one question every tax hook asks: which rows of this document does the service price?"""

from types import SimpleNamespace

from hub_erp.tax_service import tax_rows as module
from hub_erp.tax_service.__tests__.support import BETA_TAX_ACCOUNT, TAX_ACCOUNT, order


def settings(enabled=True, tax_account=TAX_ACCOUNT):
	return SimpleNamespace(enabled=enabled, tax_account=tax_account)


def test_the_rows_on_the_companys_tax_account_are_priced_while_the_service_is_on():
	doc = order()

	assert module.taxed_rows(doc, settings()) == doc.taxes


def test_a_document_with_no_row_on_the_tax_account_has_nothing_priced():
	assert module.taxed_rows(order(rows=[]), settings(tax_account=BETA_TAX_ACCOUNT)) == []


def test_nothing_is_priced_while_the_service_is_off_for_the_company():
	assert module.taxed_rows(order(), settings(enabled=False)) == []
