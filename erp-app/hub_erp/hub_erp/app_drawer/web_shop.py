# License: MIT
"""The "Web Shop" tile of the app drawer: a way from the desk to Webshop's /all-products page."""

import frappe

APP_NAME = "web_shop"
ROUTE = "/all-products"
LOGO = "/assets/hub_erp/images/app_drawer/web-shop.svg"
SEQUENCE_ID = 400


def title() -> str:
	return frappe._("Web Shop")


def is_shown(installed_apps: list[str], user_type: str) -> bool:
	"""Webshop must be installed, and the user must be one who can use the desk."""
	return "webshop" in installed_apps and user_type == "System User"


def boot_entry() -> dict:
	"""The entry for `bootinfo.app_data`, shaped like the framework's own. Empty `dock` and `desk_route`: no sidebar."""
	return {
		"on_apps_screen": True,
		"sequence_id": SEQUENCE_ID,
		"app_name": APP_NAME,
		"app_title": title(),
		"app_route": ROUTE,
		"desk_route": "",
		"app_logo_url": LOGO,
		"dock": [],
	}


def get_apps_entry() -> dict:
	"""The entry for `frappe.apps.get_apps()`, shaped like its own."""
	return {"name": APP_NAME, "title": title(), "logo": LOGO, "route": ROUTE}


def _shown_now() -> bool:
	user_type = frappe.get_cached_value("User", frappe.session.user, "user_type")
	return is_shown(frappe.get_installed_apps(), user_type)


def boot_entries() -> list[dict]:
	return [boot_entry()] if _shown_now() else []


def get_apps_entries() -> list[dict]:
	return [get_apps_entry()] if _shown_now() else []
