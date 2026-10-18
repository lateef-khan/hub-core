# License: MIT

from collections.abc import Collection

from hub_erp.external_apps.types.external_app import ExternalApp


def is_allowed(app: ExternalApp, user: str, user_roles: Collection[str]) -> bool:
	"""Administrator opens every app. Anyone else needs one of the app's roles."""
	if user == "Administrator":
		return True
	return bool(set(app.roles) & set(user_roles))
