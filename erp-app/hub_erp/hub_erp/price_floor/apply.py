# License: MIT
"""Sets up the price floor on every install and migrate of a site with the ERP (`hooks.py`): its custom fields."""

import frappe

from hub_erp.price_floor.custom_fields import apply_custom_fields

ERPNEXT_APP = "erpnext"


def apply_price_floor() -> None:
	"""The `after_install` and `after_migrate` hook of hub_erp. Does nothing on a site without the ERP."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return
	apply_custom_fields()
