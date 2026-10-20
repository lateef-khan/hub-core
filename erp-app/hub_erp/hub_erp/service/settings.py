# License: MIT
"""The "Warranty and Service" section of Support Settings: its default.

Support Settings is ERPNext's own settings page. This app adds a section to it (`custom_fields.py`). The
setting is the user's to change at any time; the default goes in only where the user has not decided yet.
"""

import frappe

SUPPORT_SETTINGS = "Support Settings"

DELIVERY_DATE = "Delivery date"
INVOICE_DATE = "Invoice date"
DEFAULT_STARTS_ON = DELIVERY_DATE


def warranty_starts_on() -> str:
	"""When a standard warranty starts: the day of the delivery, or the day of the invoice."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, "warranty_starts_on") or DEFAULT_STARTS_ON


def apply_defaults() -> list[str]:
	"""Fills what the user has not set. Returns the settings it wrote; a second run writes none."""
	# A value with no row in `tabSingles` is one nobody has saved yet. `tabSingles` has no `creation`
	# column, so the read must not use the default order.
	if frappe.db.get_value(
		"Singles", {"doctype": SUPPORT_SETTINGS, "field": "warranty_starts_on"}, "field", order_by=None
	):
		return []
	frappe.db.set_single_value(SUPPORT_SETTINGS, "warranty_starts_on", DEFAULT_STARTS_ON)
	return ["warranty_starts_on"]
