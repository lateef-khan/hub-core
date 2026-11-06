# License: MIT
"""Serial No `customer` is indexed, on every install and migrate of hub_erp (`service/apply.py`).

ERPNext has no index on it. A shop with hundreds of thousands of Serial Nos then reads the whole table for each
question of the form "which units does this customer own": the Customer form's summary (`customer_360.machines_page`)
and the number search in the Customer list (`customer_360.find`). The index turns the first into a short range read and
lets the second read only the Serial Nos that have a customer.

It is ERPNext's field, so the index is a Property Setter, as Customize Form makes one ("Index" on the field), and the
column is brought up to it (`frappe.db.updatedb`, which Customize Form calls too). A site whose Customize Form already
has a Property Setter for it, on or off, is a company's choice and is left alone.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

SERIAL_NO = "Serial No"
FIELD = "customer"
PROPERTY = "search_index"


def apply_serial_no_index() -> list[str]:
	"""Returns what it wrote; a second run returns none."""
	if frappe.db.exists(
		"Property Setter", {"doc_type": SERIAL_NO, "field_name": FIELD, "property": PROPERTY}
	):
		return []
	if frappe.get_meta(SERIAL_NO).get_field(FIELD).search_index:
		return []
	make_property_setter(SERIAL_NO, FIELD, PROPERTY, 1, "Check")
	frappe.clear_cache(doctype=SERIAL_NO)
	frappe.db.updatedb(SERIAL_NO)
	return ["serial no customer index"]
