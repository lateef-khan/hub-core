# License: MIT
"""The columns a Serial No search shows under each number: its model and its customer.

A serial is found by the start of its number (the Serial No search rule, `search/rules.py`). The Serial No search fields
(Customize Form) name what is shown under each number, for the person to read and not to search by. `apply_serial_search` adds
`item_code`, `item_name` and `customer` to the ones the site has, once (the site default `ADDED`). A field a user took out in
Customize Form stays out, and a field a user added stays in.
"""

import frappe

from hub_erp.search.engine import split_fields
from hub_erp.shared.ensure_document import ensure_document

SERIAL_NO = "Serial No"
SEARCH_FIELDS = "search_fields"
# The framework names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
SETTER = "Serial No-main-search_fields"
ADDED = "hub_erp_serial_no_search_fields_added"
WANTED = ("item_code", "item_name", "customer")


def apply_serial_search() -> bool:
	"""Adds the model and the customer to the Serial No search fields, once. Returns True when it wrote them."""
	if frappe.db.get_default(ADDED) or not frappe.db.exists("DocType", SERIAL_NO):
		return False

	frappe.db.set_default(ADDED, "1")

	kept = split_fields(current_search_fields())
	missing = [name for name in WANTED if name not in kept]
	if not missing:
		return False

	ensure_document(
		"Property Setter",
		SETTER,
		{
			"doc_type": SERIAL_NO,
			"doctype_or_field": "DocType",
			"property": SEARCH_FIELDS,
			"property_type": "Data",
			"value": ",".join(kept + missing),
		},
	)
	frappe.clear_cache(doctype=SERIAL_NO)

	return True


def current_search_fields() -> str:
	"""The search fields the site uses now: a Property Setter's value, else the Serial No DocType's own."""
	setter = frappe.db.get_value("Property Setter", SETTER, "value")
	if setter is not None:
		return setter
	return frappe.db.get_value("DocType", SERIAL_NO, SEARCH_FIELDS) or ""
