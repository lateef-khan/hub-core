# License: MIT
"""What Tax Service Settings must hold before the service can be turned on for a company. The Provider is shared,
and each row of the Companies table is checked on its own when it is on."""

import dataclasses

from hub_erp.tax_service.settings_check import problems
from hub_erp.tax_service.types.company_row import CompanyRow
from hub_erp.tax_service.types.provider_settings import ProviderSettings

GOOD_CREDENTIALS = ProviderSettings(
	account_id="1", license_key="k", company_code="ACME", environment="Sandbox"
)
GOOD = CompanyRow(
	company="Acme",
	enabled=True,
	tax_account="Sales Tax - AC",
	tax_account_company="Acme",
	credentials=GOOD_CREDENTIALS,
)
EMPTY = CompanyRow("Beta", False, "", "", ProviderSettings("", "", "", "Sandbox"))


def check(*rows, provider="Avalara"):
	return problems(provider, ["Avalara"], list(rows or [GOOD]))


def test_a_filled_in_row_has_no_problem():
	assert check() == []


def test_a_row_that_is_off_may_be_empty():
	assert check(EMPTY, provider="") == []


def test_a_row_that_is_on_needs_a_provider_from_the_list():
	assert check(provider="") == ["Choose the tax provider."]
	assert check(provider="Gone") == ["Gone is not a tax provider an installed app lists."]


def test_a_row_that_is_on_needs_the_tax_account():
	row = dataclasses.replace(GOOD, tax_account="", tax_account_company="")

	assert check(row) == ["Acme: Choose the Tax Account."]


def test_the_tax_account_must_belong_to_the_company_of_its_row():
	row = dataclasses.replace(GOOD, tax_account_company="Beta")

	assert check(row) == ["Acme: The Tax Account Sales Tax - AC belongs to Beta, not to Acme."]


def test_a_row_that_is_on_needs_each_credential():
	def with_credentials(**values):
		return dataclasses.replace(GOOD, credentials=dataclasses.replace(GOOD_CREDENTIALS, **values))

	assert check(with_credentials(account_id="")) == ["Acme: Fill in the Account ID."]
	assert check(with_credentials(license_key="")) == ["Acme: Fill in the License Key."]
	assert check(with_credentials(company_code="")) == ["Acme: Fill in the Company Code."]


def test_each_row_that_is_on_is_checked_and_a_row_that_is_off_is_not():
	broken = dataclasses.replace(GOOD, company="Gamma", tax_account="", tax_account_company="")

	assert check(GOOD, EMPTY, broken) == ["Gamma: Choose the Tax Account."]


def test_a_company_may_have_one_row_only():
	other = dataclasses.replace(GOOD, enabled=False)

	assert check(GOOD, other) == ["Acme is on two rows. Keep one row for each company."]
