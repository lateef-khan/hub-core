# License: MIT
"""The Parts Explorer is the Item Explorer, and its settings DocType is "Item Explorer Settings".

Frappe's rename keeps the saved value (a Single's rows are renamed with it) and the DocType's permissions. It runs before the
model sync, which would otherwise make a second, empty DocType from the renamed files. The page (now `item-explorer`) is made
by the model sync; the patch `remove_parts_explorer_page` makes sure the old `parts-explorer` Page record is gone. The hook is
now `hub_erp_item_explorer_filters`.
"""

import frappe

OLD_NAME = "Parts Explorer Settings"
NEW_NAME = "Item Explorer Settings"


def execute():
	if frappe.db.exists("DocType", OLD_NAME) and not frappe.db.exists("DocType", NEW_NAME):
		frappe.rename_doc("DocType", OLD_NAME, NEW_NAME, force=True)
