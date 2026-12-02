# License: MIT
"""Keeps `payments` and `webshop` before `hub_erp` in the site's list of installed apps.

The framework resolves a hook by that list, and for a DocType class override or a whitelisted method override the app
that comes last wins. hub_erp overrides Webshop's Payment Request class (payment.py), so it must come after
Webshop. `required_apps` makes that so on a site that gets hub_erp after webshop. A site that had hub_erp first
and then got webshop would have the order the other way round, and Webshop's class would win over the fix
without any error. Desk's "Update Hooks Resolution Order" button writes the same list
(frappe/core/doctype/installed_applications/installed_applications.py `update_installed_apps_order`).
"""

import json

import frappe

APP = "hub_erp"
SHOP_APPS = ("payments", "webshop")


def apps_with_shop_first(apps: list[str]) -> list[str]:
	"""The apps with `payments` then `webshop` just before `hub_erp` when they were after it, the others in their
	order. The same list when they are not installed, or already before it."""
	if APP not in apps or not all(app in apps for app in SHOP_APPS):
		return list(apps)
	if all(apps.index(app) < apps.index(APP) for app in SHOP_APPS):
		return list(apps)
	rest = [app for app in apps if app not in SHOP_APPS]
	at = rest.index(APP)
	return [*rest[:at], *SHOP_APPS, *rest[at:]]


def apply_shop_app_order() -> bool:
	"""Writes the new order when the shop apps are after hub_erp. Returns True when it wrote."""
	installed = frappe.get_installed_apps(_ensure_on_bench=True)
	wanted = apps_with_shop_first(installed)
	if wanted == installed:
		return False
	frappe.db.set_global("installed_apps", json.dumps(wanted))
	frappe.clear_cache()
	return True
