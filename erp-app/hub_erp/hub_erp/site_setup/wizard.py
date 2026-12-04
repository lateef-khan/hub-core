# License: MIT
"""Runs the framework's first-run setup wizard from code.

A new site has no language or time zone until a person finishes the wizard in the browser, and
saving most settings (System Settings among them) fails until then. This calls the wizard's own
`setup_complete` with the company app's answers (`hub_erp_company`, company_settings.py), so a new
site needs no browser.
"""

from datetime import date, timedelta

import frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup.company_settings import WHERE
from hub_erp.site_setup.types.wizard_settings import WizardSettings


def build_wizard_args(settings: WizardSettings, language_name: str, today: date) -> dict[str, str]:
	"""The form the wizard's last slide posts. The fiscal year is the one that holds `today`.

	The wizard takes the language's name ("English"), not its code ("en").
	"""
	fy_start, fy_end = fiscal_year(settings.fiscal_year_start, today)
	return {
		"language": language_name,
		"country": settings.country,
		"timezone": settings.time_zone,
		"currency": settings.currency,
		"company_name": settings.company_name,
		"company_abbr": settings.company_abbr,
		"chart_of_accounts": settings.chart_of_accounts,
		"fy_start_date": fy_start.isoformat(),
		"fy_end_date": fy_end.isoformat(),
	}


def fiscal_year(start: str, today: date) -> tuple[date, date]:
	"""The first and last day of the fiscal year that holds `today`, for a year that starts on `start`
	("MM-DD"). It ends the day before the next start."""
	month, day = (int(part) for part in start.split("-"))
	first = date(today.year, month, day)
	if first > today:
		first = date(today.year - 1, month, day)
	return first, date(first.year + 1, month, day) - timedelta(days=1)


def complete_setup_wizard(settings: WizardSettings, today: date | None = None) -> bool:
	"""Finish the wizard. True when this call ran it; False when the site had finished it already."""
	if frappe.is_setup_complete():
		return False

	language_name = _check_the_site_knows(settings)
	result = setup_complete(build_wizard_args(settings, language_name, today or date.today()))
	if (result or {}).get("status") != "ok" or not frappe.is_setup_complete():
		raise SetupError(
			f"The setup wizard did not finish (it answered {result!r}). Read the site's Error Log."
		)
	return True


def _check_the_site_knows(settings: WizardSettings) -> str:
	"""Name a wrong answer here, in plain words, not as a failed stage deep in the wizard.

	Returns the name of the language, which the wizard wants in place of its code.
	"""
	if not frappe.db.exists("Country", settings.country):
		raise SetupError(f"The country {settings.country!r} in {WHERE} is not a country the ERP knows.")
	if not frappe.db.exists("Currency", settings.currency):
		raise SetupError(f"The currency {settings.currency!r} in {WHERE} is not a currency the ERP knows.")
	language_name = frappe.db.get_value("Language", settings.language_code, "language_name")
	if not language_name:
		raise SetupError(
			f"The language code {settings.language_code!r} in {WHERE} is not a language the ERP knows."
		)
	return language_name
