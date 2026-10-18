# License: MIT

from unittest import mock

import pytest

from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup import company_settings
from hub_erp.site_setup.types.wizard_settings import WizardSettings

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
	)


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
