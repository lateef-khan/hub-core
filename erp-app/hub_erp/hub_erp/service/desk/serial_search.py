# License: MIT
"""The Serial No search shows each serial's model and its customer.

A Link field to Serial No (the Serial No box of an Issue, and the search of "Pick a serial") lists a serial by its number, and
under it the values of the DocType's search fields. ERPNext's list does not name the customer, and a serial is found by the same
fields too, so with `item_code`, `item_name` and `customer` in it a person sees the model and the owner of each hit, and a typed
customer name finds that customer's units.

The fields are added to the ones the site has, once (the site default `ADDED`). A field a user took out in Customize Form stays
out, and a field a user added stays in.
"""

import frappe

from hub_erp.shared.ensure_document import ensure_document

SERIAL_NO = "Serial No"
SEARCH_FIELDS = "search_fields"
# Frappe names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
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


def split_fields(search_fields: str) -> list[str]:
	"""Frappe reads the list as comma-separated names with the spaces around each one dropped."""
	return [name.strip() for name in search_fields.split(",") if name.strip()]
