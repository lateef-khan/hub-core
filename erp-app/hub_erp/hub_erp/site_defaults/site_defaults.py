# License: MIT
"""Site defaults every Hub company wants, applied on every install and migrate of hub_erp (`hooks.py`):

- System Settings: Frappe's "New updates are available" pop-up is off (`disable_system_update_notification`).
- Frappe CRM, only when the app is installed: its standard "About" item is hidden in the user menu.

Each step leaves a record that already holds its value, so a second run saves nothing.
"""

import frappe

from hub_erp.shared.ensure_document import ensure_document

SYSTEM_SETTINGS = {"disable_system_update_notification": 1}

CRM_APP = "crm"
CRM_SETTINGS = "FCRM Settings"
# CRM v1.87.0 (crm/hooks.py `standard_dropdown_items`): the About item is {"name1": "about", "label": "About",
# "is_standard": 1}. `name1` is unique in the table and CRM's own migrate finds its rows by it.
CRM_ABOUT_ITEM = "about"


def apply_site_defaults() -> None:
	"""The `after_install` and `after_migrate` hook of hub_erp."""
	ensure_document("System Settings", "System Settings", SYSTEM_SETTINGS)
	if CRM_APP in frappe.get_installed_apps():
		hide_crm_about()


def hide_crm_about() -> bool:
	"""Hides CRM's standard About item. Returns True when it saved. Other rows are left as they are,
	and a missing row is no error: CRM drops a standard item that a newer release no longer lists."""
	settings = frappe.get_single(CRM_SETTINGS)
	about = next(
		(
			row
			for row in settings.get("dropdown_items") or []
			if row.is_standard and row.name1 == CRM_ABOUT_ITEM
		),
		None,
	)
	if about is None or about.hidden:
		return False
	about.hidden = 1
	settings.save()
	return True
