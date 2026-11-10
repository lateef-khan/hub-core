# License: MIT
"""Contact Phone `phone` is indexed, on every install and migrate of hub_erp (`service/apply.py`).

Every number of a Contact is a row of its phone table, stored in one form (`phone/hook.py`), and the Customer list's search
finds a whole number by an exact match on that column (`customer_360.customers_by_phone`). Frappe has no index on it, so
once the customers are loaded, each search would read the whole table.

It is Frappe's field, so the index is a Property Setter, as Customize Form makes one ("Index" on the field), made once as
for Serial No `customer` (`serial_no_index.py`); the column is brought up to it (`frappe.db.updatedb`). A site whose
Customize Form already has a Property Setter for it, on or off, is a company's choice and is left alone.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

CONTACT_PHONE = "Contact Phone"
FIELD = "phone"
PROPERTY = "search_index"


def apply_phone_index() -> list[str]:
	"""Returns what it wrote; a second run returns none."""
	if frappe.db.exists(
		"Property Setter", {"doc_type": CONTACT_PHONE, "field_name": FIELD, "property": PROPERTY}
	):
		return []
	if frappe.get_meta(CONTACT_PHONE).get_field(FIELD).search_index:
		return []

	make_property_setter(CONTACT_PHONE, FIELD, PROPERTY, 1, "Check")
	frappe.clear_cache(doctype=CONTACT_PHONE)
	frappe.db.updatedb(CONTACT_PHONE)
	return ["contact phone index"]
