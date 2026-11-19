# License: MIT

import re
from unittest import mock

import pytest

from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup import company_settings
from hub_erp.site_setup.types.wizard_settings import WizardSettings

WHERE = "hub_erp_company in the company app's hooks.py"
COMPANY = {
	"company_name": "Acme Inc",
	"company_abbr": "AI",
	"country": "United States",
	"currency": "USD",
	"time_zone": "America/Chicago",
	"language_code": "en",
}


def _load(settings):
	with mock.patch.object(company_settings, "hook_settings", return_value=settings) as hook_settings:
		loaded = company_settings.load_company_settings()
	hook_settings.assert_called_once_with("hub_erp_company")
	return loaded


def test_the_wizard_answers_are_the_company_apps_hub_erp_company():
	assert _load(COMPANY) == WizardSettings(
		company_name="Acme Inc",
		company_abbr="AI",
		country="United States",
		currency="USD",
		time_zone="America/Chicago",
		language_code="en",
		fiscal_year_start="01-01",
		chart_of_accounts="Standard",
	)


def test_the_fiscal_year_start_and_chart_of_accounts_come_from_hub_erp_company_when_set():
	loaded = _load({**COMPANY, "fiscal_year_start": "04-01", "chart_of_accounts": "Standard with Numbers"})
	assert (loaded.fiscal_year_start, loaded.chart_of_accounts) == ("04-01", "Standard with Numbers")


@pytest.mark.parametrize("start", ["4-1", "04/01", "13-01", "02-29", "April"])
def test_a_fiscal_year_start_that_is_not_a_month_day_every_year_has_stops(start):
	with pytest.raises(SetupError, match=f"^Set fiscal_year_start in hub_erp_company .* not '{start}'.$"):
		_load({**COMPANY, "fiscal_year_start": start})


def test_a_missing_or_empty_field_stops_and_names_every_one():
	settings = {**COMPANY, "currency": " "}
	del settings["time_zone"]
	with pytest.raises(
		SetupError, match="^Set currency, time_zone in hub_erp_company in the company app's hooks.py.$"
	):
		_load(settings)


def test_no_hub_erp_company_names_every_field():
	with pytest.raises(
		SetupError, match="^Set company_name, company_abbr, country, currency, time_zone, language_code"
	):
		_load({})


def test_a_misspelt_field_stops_and_names_it_so_the_default_is_not_used_by_mistake():
	with pytest.raises(SetupError, match="^" + re.escape(f"{WHERE} has fiscal_year_strat. ")):
		_load({**COMPANY, "fiscal_year_strat": "04-01"})


def test_a_field_that_is_not_text_stops_and_names_it():
	with pytest.raises(SetupError, match=re.escape(f"Set currency in {WHERE} as text, not ['USD'].")):
		_load({**COMPANY, "currency": ["USD"]})
