# License: MIT
"""The Parts Explorer Script Report is gone: the Desk page of the same name replaced it. Frappe keeps a standard
Report's record in the database after its files are deleted, so this removes it, and it is no longer listed."""

import frappe

REPORT = "Parts Explorer"


def execute():
	if frappe.db.exists("Report", REPORT):
		frappe.delete_doc("Report", REPORT, force=True, ignore_permissions=True)
