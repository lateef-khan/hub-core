# License: MIT
"""The one list of State / Province boxes: the `hub_erp_state_fields` key of each installed app's hooks.py.

	hub_erp_state_fields = {"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"}}

Each row is a DocType, its state field and where that state's country comes from: the name of a field of the same
document (the form's own, or the same table row's when the DocType is a table), or `SITE_COUNTRY` for the country of
System Settings. The Desk's drop-down (public/js/state_box.js, public/js/state_forms.js) and the save check
(validate.py) both read this list, so they cannot disagree.

The framework gathers a dict key field by field from every app, in install order, so for the same DocType and state field the
last installed app's country wins. A blank country takes the row out.
"""

import frappe

HOOK = "hub_erp_state_fields"
SITE_COUNTRY = "System Settings"
BOOT_KEY = "hub_state_fields"


def state_fields() -> dict[str, dict[str, str]]:
	"""`{DocType: {state field: country field, or SITE_COUNTRY}}` from every installed app."""
	gathered = frappe.get_hooks(HOOK)
	if not isinstance(gathered, dict):
		return {}

	listed = {}
	for doctype, fields in gathered.items():
		rows = {field: countries[-1] for field, countries in fields.items() if countries and countries[-1]}
		if rows:
			listed[doctype] = rows

	return listed


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook: the list, for the Desk's drop-down."""
	bootinfo[BOOT_KEY] = state_fields()
