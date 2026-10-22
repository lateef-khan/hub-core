# License: MIT
"""The Frappe Modules "Hub ERP" and "Service" are one module now, "Hub ERP".

Frappe does not rename a Module Def that an app ships (only a custom one), so this points every record that names
"Service" at "Hub ERP" and then deletes the "Service" Module Def. The records are the ones with a Link field to
Module Def: DocType, Page, Report, Custom Field, Property Setter, Sidebar and the rest. A user's or a Module Profile's
blocked module is a plain text field, so it is moved too, with one row for each user.

It runs before the model sync, which reads the module of each DocType, Page and Report file (all in `hub_erp/`).
The migrate reads the app's module list (the cached map of each app's modules.txt) before this patch runs, and on a
site that ran the old code that map still lists "service". So the patch drops the cached map and builds it again
from the current modules.txt, or the model sync in the same migrate imports `hub_erp.service` as a module and fails.

A site that never had the "Service" module (a fresh install) has nothing to do.
"""

import frappe

NEW_MODULE = "Hub ERP"
OLD_MODULES = ("Service",)
APP = "hub_erp"
MODULE_DEF = "Module Def"
BLOCK_MODULE = "Block Module"


def execute():
	old_modules = [old for old in OLD_MODULES if frappe.db.exists(MODULE_DEF, old)]
	if not old_modules:
		return
	if not frappe.db.exists(MODULE_DEF, NEW_MODULE):
		frappe.get_doc({"doctype": MODULE_DEF, "module_name": NEW_MODULE, "app_name": APP}).insert(
			ignore_permissions=True
		)
	for doctype, fieldname in modules_links():
		table = frappe.qb.DocType(doctype)
		frappe.qb.update(table).set(table[fieldname], NEW_MODULE).where(
			table[fieldname].isin(old_modules)
		).run()
	move_blocked_modules()
	for old in old_modules:
		frappe.delete_doc(MODULE_DEF, old, force=True, ignore_permissions=True)
	frappe.cache.delete_value(["app_modules", "installed_app_modules", "module_app"])
	frappe.client_cache.delete_value("installed_app_modules")
	frappe.setup_module_map()


def modules_links() -> list[tuple[str, str]]:
	"""Each table (DocType, field) that links to Module Def, with a table in the database. A single DocType keeps its
	values elsewhere and has no Link to a module."""
	links = set()
	for parent, field in (("DocField", "parent"), ("Custom Field", "dt")):
		for row in frappe.get_all(
			parent, filters={"fieldtype": "Link", "options": MODULE_DEF}, fields=[field, "fieldname"]
		):
			links.add((row[field], row.fieldname))
	return sorted(
		(doctype, fieldname)
		for doctype, fieldname in links
		if frappe.db.table_exists(doctype) and not frappe.get_meta(doctype).issingle
	)


def move_blocked_modules():
	"""Moves the rows of Block Module (a User's and a Module Profile's list) to "Hub ERP", one row for each parent."""
	table = frappe.qb.DocType(BLOCK_MODULE)
	rows = (
		frappe.qb.from_(table)
		.select(table.name, table.parent, table.parenttype, table.module)
		.where(table.module.isin((*OLD_MODULES, NEW_MODULE)))
		.orderby(table.creation)
		.run(as_dict=True)
	)
	seen = set()
	for row in rows:
		key = (row.parenttype, row.parent)
		if key in seen:
			frappe.db.delete(BLOCK_MODULE, {"name": row.name})
			continue
		seen.add(key)
		if row.module != NEW_MODULE:
			frappe.db.set_value(BLOCK_MODULE, row.name, "module", NEW_MODULE, update_modified=False)
