# License: MIT
"""Makes the supplier's PI fields on every install and migrate of hub_erp (`hooks.py`).

- The custom fields of Supplier Quotation and its lines (`custom_fields.py`), on every run.
- Once: ERPNext's own `supplier_part_no` on a Supplier Quotation line is shown and made editable. ERPNext
  hides it and fills it from the Item, but a supplier's PI file brings the supplier's part number, and a person
  types it, so the line must show it and Data Import must take it. After the first run the three Property
  Setters are the site's: a user who changes them in Customize Form keeps the change.

It does nothing on a site without ERPNext: Supplier Quotation is ERPNext's.
"""

import frappe

from hub_erp.shared.ensure_document import ensure_document
from hub_erp.supplier_pi.custom_fields import SUPPLIER_QUOTATION_ITEM, apply_custom_fields

ERPNEXT_APP = "erpnext"
PART_NO_FIELD = "supplier_part_no"
# A site default hub_erp sets once it has opened the part number field.
PART_NO_OPENED = "hub_erp_pi_part_no_field_opened"
# What the field looks like once opened: not hidden, not read-only, and a column of the lines.
PART_NO_PROPERTIES = {"hidden": "0", "read_only": "0", "in_list_view": "1"}


def apply_supplier_pi() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the supplier's PI. Returns the Property Setters it
	wrote; a second run writes none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	apply_custom_fields()
	return open_part_no_field()


def open_part_no_field() -> list[str]:
	"""Shows `supplier_part_no` on the lines and makes it editable, once. Returns the Property Setters it wrote."""
	if frappe.db.get_default(PART_NO_OPENED):
		return []
	frappe.db.set_default(PART_NO_OPENED, "1")
	written = []
	for property_name, value in PART_NO_PROPERTIES.items():
		name = f"{SUPPLIER_QUOTATION_ITEM}-{PART_NO_FIELD}-{property_name}"
		ensure_document(
			"Property Setter",
			name,
			{
				"doc_type": SUPPLIER_QUOTATION_ITEM,
				"doctype_or_field": "DocField",
				"field_name": PART_NO_FIELD,
				"property": property_name,
				"property_type": "Check",
				"value": value,
			},
		)
		written.append(name)
	return written
