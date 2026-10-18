# License: MIT
"""The app drawer (the apps screen and the app switcher): ERPNext's and CRM's entries renamed and given
the Hub's icons, and the entries the company app adds.

The drawer reads its list in two places. `extend_boot` (the `boot_session` hook) brands the boot's
`app_data`. `get_branded_apps` stands in for `frappe.apps.get_apps` (`override_whitelisted_methods`).
"""

import frappe
from frappe.apps import get_apps

from hub_erp.app_drawer.types.app_brand import AppBrand
from hub_erp.shared.company_hooks import hook_functions

# The drawer names each app from its own `add_to_apps_screen` hook. These two are renamed to match the
# Hub's launcher tiles: the same Lucide glyph, white on the tile's colour. An app that is not here keeps
# its own entry.
APP_BRANDS = {
	"erpnext": AppBrand("ERP", "/assets/hub_erp/images/app_drawer/erp.svg"),
	"crm": AppBrand("CRM", "/assets/hub_erp/images/app_drawer/crm.svg"),
}
# The company app names here the functions that give its own `get_apps` entries (see the README).
ENTRIES_KEY = "hub_erp_app_drawer_entries"


def brand_apps(apps: list[dict]) -> list[dict]:
	"""`frappe.apps.get_apps()` entries with the title and logo of the apps in APP_BRANDS replaced.

	Returns copies: Frappe caches the list it built for the rest of the request.
	"""
	return [_branded(app, "name", "title", "logo") for app in apps]


def brand_app_data(app_data: list[dict]) -> list[dict]:
	"""The boot's `app_data` entries (they feed the apps screen and the switcher), branded the same way."""
	return [_branded(app, "app_name", "app_title", "app_logo_url") for app in app_data]


def _branded(app: dict, name_key: str, title_key: str, logo_key: str) -> dict:
	brand = APP_BRANDS.get(app.get(name_key))
	if brand is None:
		return app
	return {**app, title_key: brand.title, logo_key: brand.logo}


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook: runs after Frappe has built `bootinfo.app_data`, and before it is cached."""
	bootinfo["app_data"] = brand_app_data(bootinfo.get("app_data") or [])


def company_entries() -> list[dict]:
	"""The entries of every function the company app names in `hub_erp_app_drawer_entries`, in order.

	Each function takes no argument and returns `frappe.apps.get_apps()`-shaped entries (`name`, `title`,
	`logo`, `route`) that the signed-in user may open.
	"""
	return [entry for entries in hook_functions(ENTRIES_KEY) for entry in entries()]


@frappe.whitelist()
def get_branded_apps() -> list[dict]:
	"""Stands in for `frappe.apps.get_apps` (`override_whitelisted_methods` in hooks.py): Frappe's own
	entries, branded, then the company app's."""
	return [*brand_apps(get_apps()), *company_entries()]
