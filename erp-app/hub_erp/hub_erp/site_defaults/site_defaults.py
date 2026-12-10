# License: MIT
"""Site defaults every Hub company wants, applied on every install and migrate of hub_erp (`hooks.py`):

- System Settings: the framework's "New updates are available" pop-up is off (`disable_system_update_notification`).
- Print Settings: the PDF Generator is "chrome", once. A site default records it, so a company that picks
  another generator later keeps its choice. The ship queue's pick sheets need it (`docs/erp-app/ship-queue/pick-sheets.md`).
- Frappe CRM, only when the app is installed: its standard "About" item is hidden in the user menu.

Each step leaves a record that already holds its value, so a second run saves nothing.
"""

import frappe

SYSTEM_SETTINGS = "System Settings"
UPDATE_NOTIFICATION_OFF = "disable_system_update_notification"

PRINT_SETTINGS = "Print Settings"
PDF_GENERATOR = "pdf_generator"
CHROME = "chrome"
CHROME_MADE = "hub_erp_pdf_generator_chrome_made"

CRM_APP = "crm"
CRM_SETTINGS = "FCRM Settings"
# CRM v1.87.0 (crm/hooks.py `standard_dropdown_items`): the About item is {"name1": "about", "label": "About",
# "is_standard": 1}. `name1` is unique in the table and CRM's own migrate finds its rows by it.
CRM_ABOUT_ITEM = "about"


def apply_site_defaults() -> None:
	"""The `after_install` and `after_migrate` hook of hub_erp."""
	turn_off_update_notification()
	make_chrome_the_pdf_generator()
	if CRM_APP in frappe.get_installed_apps():
		hide_crm_about()


def turn_off_update_notification() -> bool:
	"""Turns off the update pop-up. Returns True when it wrote. It writes the one field, not the whole
	document: before the setup wizard System Settings has no language or time_zone, and a save of the
	document fails the framework's mandatory check."""
	if frappe.db.get_single_value(SYSTEM_SETTINGS, UPDATE_NOTIFICATION_OFF):
		return False
	frappe.db.set_single_value(SYSTEM_SETTINGS, UPDATE_NOTIFICATION_OFF, 1)
	return True


def make_chrome_the_pdf_generator() -> bool:
	"""Sets the PDF Generator to Chrome the first time only. Returns True when it wrote. The framework's download_multi_pdf
	with no format uses this setting, and a print format made for Chrome comes out cut off under wkhtmltopdf."""
	if frappe.db.get_default(CHROME_MADE):
		return False

	frappe.db.set_single_value(PRINT_SETTINGS, PDF_GENERATOR, CHROME)
	frappe.db.set_default(CHROME_MADE, "1")
	return True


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
