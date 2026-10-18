# License: MIT
"""The company and the site's region, as the setup wizard asks for them.

The company app sets them in its `hooks.py`, under `hub_erp_company`. They are the same for dev and
prod, so they are in git and not in `secrets/<env>.env`. The wizard runs once per site. After that,
change the Company and System Settings in ERPNext: a change to the hook does not reach a site that
finished the wizard.
"""

import re
from dataclasses import MISSING, fields
from datetime import date

from hub_erp.shared.company_hooks import hook_settings
from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup.types.wizard_settings import WizardSettings

COMPANY_KEY = "hub_erp_company"
WHERE = f"{COMPANY_KEY} in the company app's hooks.py"


def load_company_settings() -> WizardSettings:
	"""Every field of `hub_erp_company`, each the last installed app's. Stops and names a missing one.

	A field with a default (the fiscal year start and the chart of accounts) may be left out.
	"""
	settings = hook_settings(COMPANY_KEY)
	values = {field.name: str(settings.get(field.name) or "").strip() for field in fields(WizardSettings)}
	missing = [
		field.name for field in fields(WizardSettings) if field.default is MISSING and not values[field.name]
	]
	if missing:
		raise SetupError(f"Set {', '.join(missing)} in {WHERE}.")
	company = WizardSettings(**{name: value for name, value in values.items() if value})
	if not _is_month_day(company.fiscal_year_start):
		raise SetupError(
			f"Set fiscal_year_start in {WHERE} as a month-day such as 04-01, "
			f"not {company.fiscal_year_start!r}."
		)
	return company


def _is_month_day(value: str) -> bool:
	"""True for "MM-DD" of a day every year has, so not 02-29."""
	if not re.fullmatch(r"\d\d-\d\d", value):
		return False
	month, day = (int(part) for part in value.split("-"))
	try:
		date(2001, month, day)
	except ValueError:
		return False
	return True
