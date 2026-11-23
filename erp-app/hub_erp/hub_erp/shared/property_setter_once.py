# License: MIT
"""Makes a Property Setter once, by its name, and never changes one that is there."""

import frappe

PROPERTY_SETTER = "Property Setter"


def make_property_setter_once(
	doctype: str, fieldname: str | None, prop: str, property_type: str, value: str
) -> bool:
	"""Makes the Property Setter for `prop` of `doctype` (of its field `fieldname`, or of the DocType when None).

	Frappe names it `<DocType>-<field or main>-<property>` (property_setter.py `autoname`). One that is there is a
	company's choice from Customize Form, so it stays as it is, whatever its value. Returns True when it made one.
	"""
	name = f"{doctype}-{fieldname or 'main'}-{prop}"
	if frappe.db.exists(PROPERTY_SETTER, name):
		return False

	frappe.get_doc(
		{
			"doctype": PROPERTY_SETTER,
			"doctype_or_field": "DocField" if fieldname else "DocType",
			"doc_type": doctype,
			"field_name": fieldname,
			"property": prop,
			"property_type": property_type,
			"value": value,
		}
	).insert()

	return True
