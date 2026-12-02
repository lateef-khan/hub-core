# License: MIT
"""The indexes the search rules and Hub Core's lookups read, made on every install and migrate of hub_erp (`hooks.py`).

Each run makes what is missing and leaves the rest; a second run changes nothing. It does nothing on a site without the ERP,
whose DocTypes these are.

- Serial No `customer`: "which units does this customer own" (the Customer form's summary, `customer_360.machines_page`) and
  the Customer list's number search would read the whole table, as the ERP has no index on it.
- Contact Phone `phone`: the Customer list's search finds a whole number by an exact match on that column
  (`customer_360.customers_by_phone`).
- Task `serial_no` and `customer`: the Task rule finds a visit by the start of each (Field Service, the contractor portal,
  the contractor's money pages).
- The ERP's Item Search Index (Global Defaults, "Enable Item Search Index"): the Item rule finds an Item through it, and
  the ERP's own Item boxes use it too. It is turned on once a site, whatever Global Defaults holds; the site default
  `hub_erp_item_search_index_on` records that it was, so a site that turns it off later keeps that. The framework's job then
  builds the index in the background, and its scheduler finishes a build that stopped. Until the build is done, the Item
  rule reads the Item table for the page only.

Each field is indexed by a Property Setter, as Customize Form makes one ("Index" on the field), and its column is
brought up to it (`frappe.db.updatedb`, which Customize Form calls too). A site whose Customize Form already has a Property
Setter for it, on or off, is a company's choice and is left alone. A Custom Field Hub Core adds is indexed the same way,
so the framework keeps the index when it syncs the table (an index the DocType does not name is dropped then).
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.search.sqlite_search import build_index_in_background

ERPNEXT_APP = "erpnext"
PROPERTY = "search_index"

# The fields indexed by a Property Setter: (DocType, field).
INDEXED_BY_SETTER = (
	("Serial No", "customer"),
	("Contact Phone", "phone"),
	("Task", "serial_no"),
	("Task", "customer"),
)

GLOBAL_DEFAULTS = "Global Defaults"
ITEM_SEARCH_INDEX = "enable_item_search_index"
ITEM_SEARCH_INDEX_APPLIED = "hub_erp_item_search_index_on"


def apply_search_indexes() -> list[str]:
	"""The `after_install` and `after_migrate` hook. Returns the indexes it made; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []

	made = [
		f"{doctype} {field} index" for doctype, field in INDEXED_BY_SETTER if index_by_setter(doctype, field)
	]
	if turn_on_item_search_index():
		made.append("Item Search Index")

	return made


def turn_on_item_search_index() -> bool:
	"""Turns on the ERP's Item Search Index once a site, and starts its build. True when it did."""
	if not frappe.get_meta(GLOBAL_DEFAULTS).has_field(ITEM_SEARCH_INDEX):
		return False
	if frappe.db.get_default(ITEM_SEARCH_INDEX_APPLIED):
		return False

	frappe.db.set_single_value(GLOBAL_DEFAULTS, ITEM_SEARCH_INDEX, 1)
	frappe.db.set_default(ITEM_SEARCH_INDEX_APPLIED, "1")
	build_index_in_background()

	return True


def index_by_setter(doctype: str, field: str) -> bool:
	"""Indexes `field` of `doctype` through a Property Setter. True when it wrote one."""
	if frappe.db.exists("Property Setter", {"doc_type": doctype, "field_name": field, "property": PROPERTY}):
		return False
	meta_field = frappe.get_meta(doctype).get_field(field)
	if not meta_field or meta_field.search_index:
		return False

	make_property_setter(doctype, field, PROPERTY, 1, "Check")
	frappe.clear_cache(doctype=doctype)
	frappe.db.updatedb(doctype)

	return True
