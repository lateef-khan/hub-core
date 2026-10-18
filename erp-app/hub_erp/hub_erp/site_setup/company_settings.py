# License: MIT
"""The company and the site's region, as the setup wizard asks for them.

The company app sets them in its `hooks.py`, under `hub_erp_company`. They are the same for dev and
prod, so they are in git and not in `secrets/<env>.env`. The wizard runs once per site. After that,
change the Company and System Settings in ERPNext: a change to the hook does not reach a site that
finished the wizard.
"""

from dataclasses import fields

from hub_erp.shared.company_hooks import hook_settings
from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup.types.wizard_settings import WizardSettings

COMPANY_KEY = "hub_erp_company"
WHERE = f"{COMPANY_KEY} in the company app's hooks.py"


def load_company_settings() -> WizardSettings:
	"""Every field of `hub_erp_company`, each the last installed app's. Stops and names a missing one."""
	settings = hook_settings(COMPANY_KEY)
	values = {field.name: str(settings.get(field.name) or "").strip() for field in fields(WizardSettings)}
	missing = [name for name, value in values.items() if not value]
	if missing:
		raise SetupError(f"Set {', '.join(missing)} in {WHERE}.")
	return WizardSettings(**values)
