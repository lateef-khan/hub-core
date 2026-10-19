# License: MIT
"""What the purchasing settings no longer have, taken out of a site that still has it, on every install and
migrate of hub_erp (`apply.apply_purchasing`).

Buying Settings `reminder_role` and `reminder_recipients`, and their child DocType Reminder Recipient, went
when the reminder became a Notification (`reminder_notification.py`). Nothing read them, so a value a site
still holds there is dropped with them. A second run finds nothing to remove.
"""

import frappe

BUYING_SETTINGS = "Buying Settings"
# Custom Field names are `<DocType>-<fieldname>`. The Table field goes before the DocType it points to.
RETIRED_FIELDS = ("reminder_role", "reminder_recipients")
RETIRED_DOCTYPES = ("Reminder Recipient",)


def remove_retired() -> list[str]:
	"""Deletes the retired Custom Fields, their stored values and the retired DocTypes, with their tables, that are there.
	Returns what it deleted."""
	removed = []
	for fieldname in RETIRED_FIELDS:
		name = f"{BUYING_SETTINGS}-{fieldname}"
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, force=True)
			removed.append(name)
		frappe.db.delete("Singles", {"doctype": BUYING_SETTINGS, "field": fieldname})
	for doctype in RETIRED_DOCTYPES:
		deleted = bool(frappe.db.exists("DocType", doctype))
		if deleted:
			frappe.delete_doc("DocType", doctype, force=True)
		# Frappe leaves the table of a deleted DocType behind.
		dropped = bool(frappe.db.table_exists(doctype))
		if dropped:
			frappe.db.sql_ddl(f"DROP TABLE `tab{doctype}`")
		if deleted or dropped:
			removed.append(doctype)
	return removed
