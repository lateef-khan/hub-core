# License: MIT
"""The guest checkout settings: three fields on Webshop Settings (`custom_fields.py`).

- `hub_erp_guest_checkout`: guest checkout on or off. On when nobody has saved the field yet.
- `hub_erp_guest_customer_group`: the Customer Group of a guest's Customer. Empty keeps Webshop's own
  "Default Customer Group".
- `hub_erp_guest_order_link_days`: how long the link in a guest's order page and email works.
"""

import frappe
from frappe.utils import cint

WEBSHOP_SETTINGS = "Webshop Settings"
ENABLED = "hub_erp_guest_checkout"
CUSTOMER_GROUP = "hub_erp_guest_customer_group"
LINK_DAYS = "hub_erp_guest_order_link_days"
DEFAULT_LINK_DAYS = 60


def guest_checkout_enabled() -> bool:
	"""True when the shop is on and guest checkout is not switched off. A site that never saved the field has
	no stored value, and that is on."""
	if not cint(frappe.db.get_single_value(WEBSHOP_SETTINGS, "enabled")):
		return False
	stored = frappe.db.get_single_value(WEBSHOP_SETTINGS, ENABLED)
	return True if stored is None else bool(cint(stored))


def guest_customer_group() -> str | None:
	"""The Customer Group a guest's Customer gets, or None to keep Webshop's default."""
	return frappe.db.get_single_value(WEBSHOP_SETTINGS, CUSTOMER_GROUP) or None


def order_link_days() -> int:
	return cint(frappe.db.get_single_value(WEBSHOP_SETTINGS, LINK_DAYS)) or DEFAULT_LINK_DAYS


def apply_defaults() -> list[str]:
	"""Writes the on box and the link days where nobody has saved them. A custom field's default reaches a new
	document only, and Webshop Settings is a Single that exists already: without this, the first save of
	Webshop Settings would store a 0 and switch guest checkout off. Returns the fields it wrote; a second run
	returns none."""
	written = []
	for fieldname, value in ((ENABLED, 1), (LINK_DAYS, DEFAULT_LINK_DAYS)):
		# `tabSingles` has no `creation` column, so the read must not use the default order.
		stored = frappe.db.get_value(
			"Singles", {"doctype": WEBSHOP_SETTINGS, "field": fieldname}, "field", order_by=None
		)
		if not stored:
			frappe.db.set_single_value(WEBSHOP_SETTINGS, fieldname, value)
			written.append(fieldname)
	return written
