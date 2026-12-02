# License: MIT
"""The company's external apps: the apps the drawer opens in a frame, from the hook key
`hub_erp_external_apps` of the company app's hooks.py. Site setup writes the list into the External Apps
Settings record (apply_external_apps.py), so to add an app, the company adds an entry there and runs
setup. No other code changes.

Each entry is a dict with the fields of ExternalApp: `app_id`, `title`, `logo`, `url` and `roles` (a
list). The framework gathers the key from every installed app, in install order, then in each app's own order.
"""

from collections.abc import Mapping

import frappe
from pydantic import ValidationError

from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.validate_apps import validate_apps

KEY = "hub_erp_external_apps"


def load_external_apps() -> list[ExternalApp]:
	"""Every app's entries, checked. Empty when no app sets the key. Raises AppListError for an entry the
	drawer could not use."""
	apps = [app_from_entry(entry) for entry in frappe.get_hooks(KEY)]
	validate_apps(apps)
	return apps


def app_from_entry(entry) -> ExternalApp:
	"""One entry of the hook key as an ExternalApp. A field it does not know, a field that is not text, or roles
	that are not a list of names, is refused, so a typo does not drop a field."""
	try:
		return ExternalApp.model_validate(entry)
	except ValidationError as error:
		raise AppListError(_what_to_change(entry, error)) from error


def _what_to_change(entry, error: ValidationError) -> str:
	"""The first problem of the entry, in words for the company app's developer."""
	if not isinstance(entry, Mapping):
		return f"Each entry of {KEY} must be a dict, not {entry!r}."

	problems = error.errors()
	unknown = [str(problem["loc"][0]) for problem in problems if problem["type"] == "extra_forbidden"]
	if unknown:
		fields = ", ".join(ExternalApp.model_fields)
		return f"An entry of {KEY} has {', '.join(unknown)}. Its fields are {fields}."

	app_id = entry.get("app_id")
	field = problems[0]["loc"][0]
	if field == "roles":
		return f"The roles of '{app_id}' in {KEY} must be a list of role names."

	return f"The {field} of '{app_id}' in {KEY} must be text, not {problems[0]['input']!r}."
