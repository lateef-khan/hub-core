# License: MIT
"""Site defaults a shop needs, applied once on the install and the migrate of hub_erp (`hooks.py`):

- Portal Settings: the default role of a portal user is Customer, and the portal menu is cut to what a shop
  customer uses. The rows for Projects, Quotations, Issues, Timesheets and Material Requests are ticked off; Orders,
  Invoices, Shipments, Addresses and the supplier rows stay.
- Website Settings: sign-ups are on (the framework ships them off), so a customer can make an account.
- System Settings: "Login with email link" is on (the framework ships it on), so a customer signs in with a link and
  needs no password.

Guest checkout (shop/guest/) is a field on Webshop Settings that is on until someone unticks it, so it needs no
default here. Without it Webshop sends a guest who adds to the cart to the login page
(webshop/public/js/shopping_cart.js:81-87), unless Webshop Settings, "Redirect on Action" names another page.

Each default is the site's to change afterwards. A site default records that a group was applied, so a later run
never writes the group again: a person who turns sign-ups off, or ticks a menu row back on, keeps that.
"""

import frappe

PORTAL_SETTINGS = "Portal Settings"
WEBSITE_SETTINGS = "Website Settings"
SYSTEM_SETTINGS = "System Settings"

DEFAULT_ROLE = "Customer"
# The portal menu rows a shop customer does not use, by the DocType each row opens.
HIDDEN_MENU_DOCTYPES = ("Project", "Quotation", "Issue", "Timesheet", "Material Request")

# Site defaults that record a group was applied.
SETTINGS_APPLIED = "hub_erp_shop_settings_applied"
MENU_SLIMMED = "hub_erp_shop_portal_menu_slimmed"


def apply_shop_defaults() -> list[str]:
	"""Returns the groups it wrote; a second run returns none."""
	done = []
	if _apply_once(SETTINGS_APPLIED, _set_settings):
		done.append("shop settings")
	if _apply_once(MENU_SLIMMED, _slim_portal_menu):
		done.append("portal menu")
	return done


def _apply_once(marker: str, step) -> bool:
	"""Runs the step unless its marker is set. A step returns None when the site is not ready for it (no
	marker then, so the next run tries again), else whether it wrote."""
	if frappe.db.get_default(marker):
		return False
	wrote = step()
	if wrote is None:
		return False
	frappe.db.set_default(marker, "1")
	return wrote


def _set_settings() -> bool:
	wrote = False
	if not frappe.db.get_single_value(PORTAL_SETTINGS, "default_role"):
		frappe.db.set_single_value(PORTAL_SETTINGS, "default_role", DEFAULT_ROLE)
		wrote = True
	if frappe.db.get_single_value(WEBSITE_SETTINGS, "disable_signup"):
		frappe.db.set_single_value(WEBSITE_SETTINGS, "disable_signup", 0)
		wrote = True
	if not frappe.db.get_single_value(SYSTEM_SETTINGS, "login_with_email_link"):
		frappe.db.set_single_value(SYSTEM_SETTINGS, "login_with_email_link", 1)
		wrote = True
	return wrote


def _slim_portal_menu() -> bool | None:
	"""Ticks off the rows a shop does not use. None while the menu has no rows: the framework fills it in its own
	migrate step, after an install."""
	settings = frappe.get_single(PORTAL_SETTINGS)
	rows = settings.get("menu") or []
	if not rows:
		return None
	hidden = [row for row in rows if row.reference_doctype in HIDDEN_MENU_DOCTYPES and row.enabled]
	if not hidden:
		return False
	for row in hidden:
		row.enabled = 0
	settings.save()
	return True
