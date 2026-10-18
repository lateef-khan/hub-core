# License: MIT
"""The company's external apps: the apps the drawer opens in a frame, from the hook key
`hub_erp_external_apps` of the company app's hooks.py. Site setup writes the list into the External Apps
Settings record (apply_external_apps.py), so to add an app, the company adds an entry there and runs
setup. No other code changes.

Each entry is a dict with the fields of ExternalApp: `app_id`, `title`, `logo`, `url` and `roles` (a
list). Frappe gathers the key from every installed app, in install order, then in each app's own order.
"""

from collections.abc import Mapping

import frappe

from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.validate_apps import validate_apps

KEY = "hub_erp_external_apps"
FIELDS = ("app_id", "title", "logo", "url", "roles")


def load_external_apps() -> list[ExternalApp]:
	"""Every app's entries, checked. Empty when no app sets the key. Raises AppListError for an entry the
	drawer could not use."""
	apps = [app_from_entry(entry) for entry in frappe.get_hooks(KEY)]
	validate_apps(apps)
	return apps


def app_from_entry(entry) -> ExternalApp:
	"""One entry of the hook key as an ExternalApp. A field it does not know, or roles that are not a list
	of names, is refused, so a typo does not drop a field."""
	if not isinstance(entry, Mapping):
		raise AppListError(f"Each entry of {KEY} must be a dict, not {entry!r}.")
	unknown = sorted(set(entry) - set(FIELDS))
	if unknown:
		raise AppListError(f"An entry of {KEY} has {', '.join(unknown)}. Its fields are {', '.join(FIELDS)}.")
	roles = entry.get("roles") or []
	if isinstance(roles, str) or not all(isinstance(role, str) for role in roles):
		raise AppListError(f"The roles of '{entry.get('app_id')}' in {KEY} must be a list of role names.")
	return ExternalApp(
		app_id=str(entry.get("app_id") or ""),
		title=str(entry.get("title") or ""),
		logo=str(entry.get("logo") or ""),
		url=str(entry.get("url") or ""),
		roles=tuple(roles),
	)
