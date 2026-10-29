# License: MIT
"""What the Desk asks about dealers."""

import frappe

from hub_erp.service.dealers import settings


@frappe.whitelist()
def is_dealer_group(group: str) -> bool:
	"""Whether a Customer of `group` is a dealer, for the Customer form's Preferred Contractors section."""
	return settings.is_dealer_group(group)
