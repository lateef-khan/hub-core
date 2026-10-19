# License: MIT
"""Makes the purchasing fields, fills their defaults and makes the starting PO Email Template and the reminder
Notification once, on every install and migrate of hub_erp (`hooks.py`). It also removes the settings the purchasing
section no longer has.

It does nothing on a site without ERPNext: Supplier Group and Buying Settings are ERPNext's.
"""

import frappe

from hub_erp.purchasing.custom_fields import apply_custom_fields
from hub_erp.purchasing.email_template import apply_po_email_template
from hub_erp.purchasing.reminder_notification import apply_reminder_notification
from hub_erp.purchasing.retired import remove_retired
from hub_erp.purchasing.settings import apply_defaults

ERPNEXT_APP = "erpnext"


def apply_purchasing() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the purchasing settings, and a site setup step.
	Returns what it removed, the defaults it wrote, what it did for the Email Template and the Notification it made; a
	second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	removed = remove_retired()
	apply_custom_fields()
	return removed + apply_defaults() + apply_po_email_template() + apply_reminder_notification()
