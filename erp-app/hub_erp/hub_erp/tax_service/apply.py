# License: MIT
"""Makes the fields of the tax service on every install and migrate of hub_erp (`hooks.py`).

It does nothing on a site without ERPNext: Quotation, Sales Order, Sales Invoice, Item and Item Group are ERPNext's.
"""

import frappe

from hub_erp.tax_service.custom_fields import apply_custom_fields

ERPNEXT_APP = "erpnext"


def apply_tax_service() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the tax service, and a site setup step."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []

	apply_custom_fields()

	return ["tax service fields"]
