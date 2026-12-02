# License: MIT
"""The app drawer (the apps screen and the app switcher): the ERP's and CRM's entries renamed and given
the Hub's icons, and the Web Shop tile (web_shop.py), and the company's external apps (external_apps/).

The drawer reads its list in two places. `extend_boot` (the `boot_session` hook) brands the boot's
`app_data`; external_apps/apps.py adds the external apps to it in `extend_bootinfo`. `get_branded_apps`
stands in for `frappe.apps.get_apps` (`override_whitelisted_methods`).
"""

import frappe
from frappe.apps import get_apps

from hub_erp.app_drawer import web_shop
from hub_erp.app_drawer.types.app_brand import AppBrand
from hub_erp.external_apps.apps import external_app_entries

# The drawer names each app from its own `add_to_apps_screen` hook. These two are renamed to match the
# Hub's launcher tiles: the same Lucide glyph, white on the tile's colour. An app that is not here keeps
# its own entry.
APP_BRANDS = {
	"erpnext": AppBrand("ERP", "/assets/hub_erp/images/app_drawer/erp.svg"),
	"crm": AppBrand("CRM", "/assets/hub_erp/images/app_drawer/crm.svg"),
}


def brand_apps(apps: list[dict]) -> list[dict]:
	"""`frappe.apps.get_apps()` entries with the title and logo of the apps in APP_BRANDS replaced.

	Returns copies: the framework caches the list it built for the rest of the request.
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
	"""`boot_session` hook: runs after the framework has built `bootinfo.app_data`, and before it is cached."""
	bootinfo["app_data"] = [*brand_app_data(bootinfo.get("app_data") or []), *web_shop.boot_entries()]


@frappe.whitelist()
def get_branded_apps() -> list[dict]:
	"""Stands in for `frappe.apps.get_apps` (`override_whitelisted_methods` in hooks.py): the framework's own
	entries, branded, then the Web Shop tile and the external apps this user may open."""
	return [*brand_apps(get_apps()), *web_shop.get_apps_entries(), *external_app_entries()]
