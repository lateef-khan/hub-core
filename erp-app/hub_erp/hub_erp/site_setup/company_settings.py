# License: MIT
"""The company and the site's region, as the setup wizard asks for them.

The company app sets them in its `hooks.py`, under `hub_erp_company`. They are the same for dev and
prod, so they are in git and not in `secrets/<env>.env`. The wizard runs once per site. After that,
change the Company and System Settings in ERPNext: a change to the hook does not reach a site that
finished the wizard.
"""

from pydantic import ValidationError

from hub_erp.shared.company_hooks import hook_settings
from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup.types.wizard_settings import WizardSettings

COMPANY_KEY = "hub_erp_company"
WHERE = f"{COMPANY_KEY} in the company app's hooks.py"


def load_company_settings() -> WizardSettings:
	"""Every field of `hub_erp_company`, each the last installed app's. Stops and names a missing, unknown or
	wrong field.

	A field with a default (the fiscal year start and the chart of accounts) may be left out.
	"""
	try:
		return WizardSettings.model_validate(hook_settings(COMPANY_KEY))
	except ValidationError as error:
		raise SetupError(_what_to_change(error)) from error


def _what_to_change(error: ValidationError) -> str:
	"""One message for the person running setup, with every problem in it."""
	problems = error.errors()
	missing = [_field(problem) for problem in problems if problem["type"] == "missing"]
	unknown = [_field(problem) for problem in problems if problem["type"] == "extra_forbidden"]

	sentences = []
	if missing:
		sentences.append(f"Set {', '.join(missing)} in {WHERE}.")

	if unknown:
		known = ", ".join(WizardSettings.model_fields)
		sentences.append(f"{WHERE} has {', '.join(unknown)}. Its fields are {known}.")

	for problem in problems:
		if problem["type"] == "month_day":
			sentences.append(
				f"Set fiscal_year_start in {WHERE} as a month-day such as 04-01, not {problem['input']!r}."
			)
		elif problem["type"] not in ("missing", "extra_forbidden"):
			sentences.append(f"Set {_field(problem)} in {WHERE} as text, not {problem['input']!r}.")

	return " ".join(sentences)


def _field(problem) -> str:
	return ".".join(str(part) for part in problem["loc"])
