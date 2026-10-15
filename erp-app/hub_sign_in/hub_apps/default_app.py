# License: MIT

from collections.abc import Mapping

# The app a guest `/login` is for when nothing says which (no `hub_default_app`, no `redirect-to`).
FALLBACK_APP = "erp"


def default_app(value: object, apps: Mapping[str, str]) -> str:
	"""The app a guest `/login` with no other hint is for: `hub_default_app` if the site lists it, else `erp`."""
	if isinstance(value, str) and value in apps:
		return value
	return FALLBACK_APP
