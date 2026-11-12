# License: MIT
"""Makes the Shipping % field on every install and migrate of hub_erp (`hooks.py`).

It does nothing on a site without ERPNext: Shipping Rule Condition is ERPNext's.
"""

import frappe

from hub_erp.shipping_percent.custom_fields import apply_custom_fields

ERPNEXT_APP = "erpnext"


def apply_shipping_percent() -> None:
	"""The `after_install` and `after_migrate` hook for the Shipping % field."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return

	apply_custom_fields()
