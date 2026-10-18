# License: MIT

from dataclasses import replace
from datetime import date
from unittest import mock

import pytest

from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup import wizard
from hub_erp.site_setup.types.wizard_settings import WizardSettings

SETTINGS = WizardSettings(
	company_name="Acme Inc",
	company_abbr="AI",
	country="Canada",
	currency="CAD",
	time_zone="America/Toronto",
	language_code="en",
)


def test_the_wizard_form_has_what_frappes_wizard_reads():
	assert wizard.build_wizard_args(SETTINGS, "English", date(2026, 10, 15)) == {
		"language": "English",
		"country": "Canada",
		"timezone": "America/Toronto",
		"currency": "CAD",
		"company_name": "Acme Inc",
		"company_abbr": "AI",
		"chart_of_accounts": "Standard",
		"fy_start_date": "2026-01-01",
		"fy_end_date": "2026-12-31",
	}


@pytest.mark.parametrize(
	("today", "fy_start_date", "fy_end_date"),
	[
		(date(2026, 10, 15), "2026-04-01", "2027-03-31"),
		(date(2027, 2, 10), "2026-04-01", "2027-03-31"),
		(date(2026, 4, 1), "2026-04-01", "2027-03-31"),
		(date(2026, 3, 31), "2025-04-01", "2026-03-31"),
	],
)
def test_an_april_to_march_fiscal_year_is_the_one_that_holds_the_run_day(today, fy_start_date, fy_end_date):
	settings = replace(
		SETTINGS,
		fiscal_year_start="04-01",
		chart_of_accounts="Canada - Plan comptable pour les provinces francophones",
	)
	args = wizard.build_wizard_args(settings, "English", today)
	assert (args["fy_start_date"], args["fy_end_date"]) == (fy_start_date, fy_end_date)
	assert args["chart_of_accounts"] == "Canada - Plan comptable pour les provinces francophones"


@pytest.fixture
def site():
	"""A new site: the wizard is not done, and it knows every answer. A finished wizard flips it."""
	with (
		mock.patch.object(wizard, "frappe") as frappe,
		mock.patch.object(wizard, "setup_complete") as setup_complete,
	):
		frappe.is_setup_complete.side_effect = lambda: setup_complete.called
		frappe.db.exists.return_value = True
		frappe.db.get_value.return_value = "English"
		setup_complete.return_value = {"status": "ok"}
		yield frappe, setup_complete


def test_a_new_site_gets_the_wizard(site):
	_, setup_complete = site
	assert wizard.complete_setup_wizard(SETTINGS, date(2026, 10, 15)) is True
	setup_complete.assert_called_once_with(wizard.build_wizard_args(SETTINGS, "English", date(2026, 10, 15)))


def test_a_site_that_finished_the_wizard_is_left_alone(site):
	frappe, setup_complete = site
	frappe.is_setup_complete.side_effect = None
	frappe.is_setup_complete.return_value = True
	assert wizard.complete_setup_wizard(SETTINGS) is False
	setup_complete.assert_not_called()


@pytest.mark.parametrize(("doctype", "word"), [("Country", "country"), ("Currency", "currency")])
def test_a_country_or_currency_the_site_does_not_know_is_named_before_the_wizard_runs(site, doctype, word):
	frappe, setup_complete = site
	frappe.db.exists.side_effect = lambda checked, *_: checked != doctype
	with pytest.raises(SetupError, match=f"The {word} .* in hub_erp_company in the company app's hooks.py"):
		wizard.complete_setup_wizard(SETTINGS)
	setup_complete.assert_not_called()


def test_a_language_code_the_site_does_not_know_is_named_before_the_wizard_runs(site):
	frappe, setup_complete = site
	frappe.db.get_value.return_value = None
	with pytest.raises(
		SetupError, match="The language code 'en' in hub_erp_company in the company app's hooks.py"
	):
		wizard.complete_setup_wizard(SETTINGS)
	setup_complete.assert_not_called()


def test_the_wizard_gets_the_language_name_that_goes_with_the_code(site):
	frappe, setup_complete = site
	frappe.db.get_value.return_value = "Deutsch"
	wizard.complete_setup_wizard(SETTINGS, date(2026, 10, 15))
	frappe.db.get_value.assert_called_once_with("Language", "en", "language_name")
	assert setup_complete.call_args.args[0]["language"] == "Deutsch"


def test_a_wizard_that_does_not_finish_is_an_error(site):
	frappe, _ = site
	frappe.is_setup_complete.side_effect = None
	frappe.is_setup_complete.return_value = False
	with pytest.raises(SetupError, match="did not finish"):
		wizard.complete_setup_wizard(SETTINGS)
