# License: MIT
"""Makes the service fields and their defaults on every install and migrate of hub_erp (`hooks.py`).

It does nothing on a site without ERPNext: Item, Sales Invoice, Support Settings,
Company, Issue, Warranty Claim, Shipment and Purchase Receipt are ERPNext's.
"""

import frappe

from hub_erp.service.billing_custom_fields import apply_billing_custom_fields
from hub_erp.service.contractors.apply import apply_contractors
from hub_erp.service.custom_fields import apply_custom_fields
from hub_erp.service.dealers.apply import apply_dealers
from hub_erp.service.override_rights import apply_override_rights
from hub_erp.service.resolution_types import seed_resolution_types
from hub_erp.service.rma.custom_fields import apply_rma_custom_fields
from hub_erp.service.rma.seeds import seed_types
from hub_erp.service.settings import apply_defaults
from hub_erp.service.terms import seed_components

ERPNEXT_APP = "erpnext"


def apply_service() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the service side. Returns the defaults, the RMA Types, the
	Resolution Types, the dealer group, the Warranty Components, the contractor settings and the roles given rights on a
	claim's Coverage Override it wrote; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	apply_custom_fields()
	apply_rma_custom_fields()
	apply_billing_custom_fields()
	return (
		apply_defaults()
		+ seed_types()
		+ seed_resolution_types()
		+ seed_components()
		+ apply_dealers()
		+ apply_contractors()
		+ [f"Coverage Override rights of {role}" for role in apply_override_rights()]
	)
