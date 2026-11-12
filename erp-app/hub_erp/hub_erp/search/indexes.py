# License: MIT
"""The indexes the search rules and Hub Core's lookups read, made on every install and migrate of hub_erp (`hooks.py`).

Each run makes what is missing and leaves the rest; a second run changes nothing. It does nothing on a site without ERPNext,
whose DocTypes these are.

- Serial No `customer`: "which units does this customer own" (the Customer form's summary, `customer_360.machines_page`) and
  the Customer list's number search would read the whole table, as ERPNext has no index on it.
- Contact Phone `phone`: the Customer list's search finds a whole number by an exact match on that column
  (`customer_360.customers_by_phone`).
- Task `serial_no` and `customer`: the Task rule finds a visit by the start of each (Field Service, the contractor portal,
  the contractor's money pages).

Each field is indexed by a Property Setter, as Customize Form makes one ("Index" on the field), and its column is
brought up to it (`frappe.db.updatedb`, which Customize Form calls too). A site whose Customize Form already has a Property
Setter for it, on or off, is a company's choice and is left alone. A Custom Field Hub Core adds is indexed the same way,
so Frappe keeps the index when it syncs the table (an index the DocType does not name is dropped then).
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ERPNEXT_APP = "erpnext"
PROPERTY = "search_index"

# The fields indexed by a Property Setter: (DocType, field).
INDEXED_BY_SETTER = (
	("Serial No", "customer"),
	("Contact Phone", "phone"),
	("Task", "serial_no"),
	("Task", "customer"),
)


def apply_search_indexes() -> list[str]:
	"""The `after_install` and `after_migrate` hook. Returns the indexes it made; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []

	return [
		f"{doctype} {field} index" for doctype, field in INDEXED_BY_SETTER if index_by_setter(doctype, field)
	]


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
