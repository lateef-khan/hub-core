# License: MIT
"""The price floor's one setting: Selling Settings > "Price Floor Override Role" (`custom_fields.py`)."""

import frappe

SELLING_SETTINGS = "Selling Settings"
OVERRIDE_ROLE = "price_floor_override_role"


def override_role() -> str | None:
	"""The role that may save a price below a floor, or None: nobody may."""
	return (frappe.db.get_single_value(SELLING_SETTINGS, OVERRIDE_ROLE) or "").strip() or None
