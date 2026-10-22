# License: MIT
"""The `parts-explorer` Desk page is now `item-explorer`. Frappe's model sync deletes the old Page record as an orphan;
this removes it if it is still there, so `/app/parts-explorer` is gone."""

import frappe

PAGE = "parts-explorer"


def execute():
	if frappe.db.exists("Page", PAGE):
		frappe.delete_doc("Page", PAGE, force=True, ignore_permissions=True)
