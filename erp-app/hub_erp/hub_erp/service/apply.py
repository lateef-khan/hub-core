# License: MIT
"""Makes the service fields and their defaults on every install and migrate of hub_erp (`hooks.py`).

It does nothing on a site without ERPNext: Item, Sales Invoice, Support Settings,
Company, Issue and Warranty Claim are ERPNext's.
"""

import frappe

from hub_erp.service.custom_fields import apply_custom_fields
from hub_erp.service.settings import apply_defaults

ERPNEXT_APP = "erpnext"


def apply_service() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the service side. Returns the defaults it wrote; a
	second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	apply_custom_fields()
	return apply_defaults()
