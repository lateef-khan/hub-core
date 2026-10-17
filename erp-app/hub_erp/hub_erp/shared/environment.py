# License: MIT
"""Reads setup's settings from the process environment.

The company's site setup script passes every setting in as an environment variable, never on a
command line. Each one comes from an `ERPNEXT_<NAME>` key in `secrets/<env>.env`, and `HUB_ERP_ENV`
names that `<env>`.
"""

from collections.abc import Mapping

from hub_erp.shared.types.setup_error import SetupError

ENV_KEY = "HUB_ERP_ENV"
DEV = "dev"
PROD = "prod"


def deployment(environ: Mapping[str, str]) -> str:
	"""`dev` or `prod`: which `secrets/<env>.env` the settings came from."""
	value = environ.get(ENV_KEY, "")
	if value not in (DEV, PROD):
		raise SetupError(f"{ENV_KEY} must be dev or prod. The site setup script sets it.")
	return value


def read_setting(environ: Mapping[str, str], name: str, dev_default: str | None = None) -> str:
	"""The setting `name`. Only dev may fall back to `dev_default`; prod stops when it is empty."""
	value = environ.get(name, "").strip()
	if value:
		return value
	env = deployment(environ)
	if env == DEV and dev_default:
		return dev_default
	raise SetupError(f"ERPNEXT_{name} must be set in secrets/{env}.env.")
