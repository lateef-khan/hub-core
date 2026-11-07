# License: MIT
"""What Tax Service Settings must hold before the service can be turned on."""

import dataclasses

from hub_erp.tax_service.settings_check import problems
from hub_erp.tax_service.types.provider_settings import ProviderSettings

GOOD = ProviderSettings(account_id="1", license_key="k", company_code="ACME", environment="Sandbox")


def check(enabled=True, provider="Avalara", account="Sales Tax - AC", credentials=GOOD):
	return problems(enabled, provider, ["Avalara"], account, credentials)


def test_a_filled_in_service_has_no_problem():
	assert check() == []


def test_a_service_that_is_off_may_be_empty():
	empty = ProviderSettings("", "", "", "Sandbox")

	assert check(enabled=False, provider="", account="", credentials=empty) == []


def test_a_service_that_is_on_needs_a_provider_from_the_list():
	assert check(provider="") == ["Choose the tax provider."]
	assert check(provider="Gone") == ["Gone is not a tax provider an installed app lists."]


def test_a_service_that_is_on_needs_the_tax_account():
	assert check(account="") == ["Choose the Tax Account."]


def test_a_service_that_is_on_needs_each_credential():
	assert check(credentials=dataclasses.replace(GOOD, account_id="")) == ["Fill in the Account ID."]
	assert check(credentials=dataclasses.replace(GOOD, license_key="")) == ["Fill in the License Key."]
	assert check(credentials=dataclasses.replace(GOOD, company_code="")) == ["Fill in the Company Code."]
