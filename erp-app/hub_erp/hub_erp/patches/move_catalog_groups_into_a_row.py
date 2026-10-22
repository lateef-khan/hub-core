# License: MIT
"""Shop Catalog Settings used to hold a list of Item Groups. It now holds rows, and each row has its own Item Groups.
The old list becomes one row with no filters, so a site keeps the Items it lists. It runs after the model sync, which
made the new table; the old table is dropped later, with its DocType, when the migrate removes orphan DocTypes."""

import frappe

SETTINGS = "Shop Catalog Settings"
OLD_TABLE = "Shop Catalog Item Group"


def execute():
	if not frappe.db.table_exists(OLD_TABLE):
		return
	groups = frappe.db.sql_list(
		f"select item_group from `tab{OLD_TABLE}` where parent = %s and parenttype = %s and parentfield = 'item_groups' "  # noqa: S608
		"order by idx",
		(SETTINGS, SETTINGS),
	)
	settings = frappe.get_doc(SETTINGS)
	if not groups or settings.rows:
		return
	settings.append("rows", {"title": "Item groups", "item_groups": "\n".join(groups)})
	settings.flags.ignore_validate = True
	settings.save(ignore_permissions=True)
