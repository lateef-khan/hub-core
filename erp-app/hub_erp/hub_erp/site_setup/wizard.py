# License: MIT
"""Runs Frappe's first-run setup wizard from code.

A new site has no language or time zone until a person finishes the wizard in the browser, and
saving most settings (System Settings among them) fails until then. This calls the wizard's own
`setup_complete` with the company app's answers (`hub_erp_company`, company_settings.py), so a new
site needs no browser.
"""

from datetime import date

import frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup.company_settings import WHERE
from hub_erp.site_setup.types.wizard_settings import WizardSettings

# The wizard's default chart of accounts. Change it in ERPNext afterwards when the company needs another.
CHART_OF_ACCOUNTS = "Standard"


def build_wizard_args(settings: WizardSettings, language_name: str, today: date) -> dict[str, str]:
	"""The form the wizard's last slide posts. The fiscal year is the calendar year of `today`.

	The wizard takes the language's name ("English"), not its code ("en").
	"""
	return {
		"language": language_name,
		"country": settings.country,
		"timezone": settings.time_zone,
		"currency": settings.currency,
		"company_name": settings.company_name,
		"company_abbr": settings.company_abbr,
		"chart_of_accounts": CHART_OF_ACCOUNTS,
		"fy_start_date": f"{today.year}-01-01",
		"fy_end_date": f"{today.year}-12-31",
	}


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
		raise SetupError(f"The country {settings.country!r} in {WHERE} is not an ERPNext country.")
	if not frappe.db.exists("Currency", settings.currency):
		raise SetupError(f"The currency {settings.currency!r} in {WHERE} is not an ERPNext currency.")
	language_name = frappe.db.get_value("Language", settings.language_code, "language_name")
	if not language_name:
		raise SetupError(
			f"The language code {settings.language_code!r} in {WHERE} is not an ERPNext language."
		)
	return language_name
