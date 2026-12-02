# License: MIT
"""Makes a Property Setter once, by its name, and never changes one that is there or one that staff deleted."""

import frappe

PROPERTY_SETTER = "Property Setter"


def make_property_setter_once(
	doctype: str, fieldname: str | None, prop: str, property_type: str, value: str
) -> bool:
	"""Makes the Property Setter for `prop` of `doctype` (of its field `fieldname`, or of the DocType when None).

	The framework names it `<DocType>-<field or main>-<property>` (property_setter.py `autoname`). One that is there is a
	company's choice from Customize Form, so it stays as it is, whatever its value. A site default records that
	the setter was made once, or was there already. Customize Form deletes a setter whose value goes back to the
	field's own value (a flag unticked, customize_form.py), so a setter that is gone but recorded is the company's
	choice too, and is not made again. Returns True when it made one.
	"""
	name = f"{doctype}-{fieldname or 'main'}-{prop}"
	made = f"hub_erp_property_setter_made:{name}"
	if frappe.db.get_default(made):
		return False

	frappe.db.set_default(made, "1")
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
