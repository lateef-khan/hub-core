# License: MIT
"""The fields that let one Item have many suppliers, and that let Item search find an Item by any supplier's
part number. Applied on every install and migrate of hub_erp (`hooks.py`); a second run saves nothing.

- Item Supplier `supplier_part_name` (Odoo `product.supplierinfo.product_name`) and `min_order_qty`
  (Odoo `product.supplierinfo.min_qty`). ERPNext's own `supplier` and `supplier_part_no` stay as they are.
- Item `supplier_part_numbers`, read-only, filled on Item validate (`part_numbers.py`). Each run also fills it
  on an Item whose stored value differs from its Item Supplier rows, without a save.
- Item's search fields: `supplier_part_numbers` is added once to the ones the site has. The site's own list is
  kept, and a field a user added is never removed. A user who removes it later keeps it removed.

ERPNext's Item search (`erpnext.controllers.queries.item_query`) and its optional full-text index
(`stock/doctype/item/item_search.py`) both read the Item's search fields.
"""

import frappe

from hub_erp.item_suppliers.part_numbers import SUPPLIER_PART_NO, SUPPLIER_PART_NUMBERS, join_part_numbers
from hub_erp.shared.ensure_document import ensure_document

ERPNEXT_APP = "erpnext"
ITEM = "Item"
ITEM_SUPPLIER = "Item Supplier"
PROPERTY_SETTER = "Property Setter"
# Frappe names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
SEARCH_FIELDS_SETTER = "Item-main-search_fields"
SEARCH_FIELDS = "search_fields"
# A site default hub_erp sets once it has added `supplier_part_numbers` to the search fields.
SEARCH_FIELD_ADDED = "hub_erp_supplier_part_numbers_search_field_added"

# Each is a Custom Field. `insert_after` names an ERPNext field of Item Supplier or Item (v16).
CUSTOM_FIELDS = (
	{
		"dt": ITEM_SUPPLIER,
		"fieldname": "supplier_part_name",
		"fieldtype": "Data",
		"label": "Supplier Part Name",
		"insert_after": "supplier_part_no",
		"in_list_view": 1,
		"description": "What this supplier calls the part.",
	},
	{
		"dt": ITEM_SUPPLIER,
		"fieldname": "min_order_qty",
		"fieldtype": "Float",
		"label": "Minimum Order Qty",
		"insert_after": "supplier_part_name",
		"default": "0",
		"in_list_view": 1,
		"description": (
			"The least this supplier sells in one order. 0 means no minimum. "
			"Only stored for now: the automatic order rule that will use it comes later."
		),
	},
	{
		"dt": ITEM,
		"fieldname": SUPPLIER_PART_NUMBERS,
		"fieldtype": "Small Text",
		"label": "Supplier Part Numbers",
		"insert_after": "supplier_items",
		"read_only": 1,
		"description": (
			"Every supplier part number of the Suppliers table, filled on save. "
			"Item search finds this item by any of them."
		),
	},
)


def apply_item_suppliers() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns what it saved, or an empty list.
	Does nothing on a site without ERPNext, which has no Item."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	saved = [
		f"{field['dt']}.{field['fieldname']}"
		for field in CUSTOM_FIELDS
		if ensure_document("Custom Field", f"{field['dt']}-{field['fieldname']}", field)
	]
	saved.extend(f"{ITEM} {name}.{SUPPLIER_PART_NUMBERS}" for name in fill_part_numbers())
	if add_search_field():
		saved.append(f"{ITEM}.{SEARCH_FIELDS}")
	return saved


def fill_part_numbers() -> list[str]:
	"""Writes `supplier_part_numbers` on each Item whose stored value is not the one its Item Supplier rows
	give, with no save and no new `modified`. Returns the Items it wrote."""
	rows = {}
	for row in frappe.get_all(
		ITEM_SUPPLIER,
		filters={"parenttype": ITEM},
		fields=["parent", SUPPLIER_PART_NO],
		order_by="parent asc, idx asc",
	):
		rows.setdefault(row["parent"], []).append(row)
	written = []
	for item in frappe.get_all(ITEM, fields=["name", SUPPLIER_PART_NUMBERS]):
		wanted = join_part_numbers(rows.get(item["name"]))
		if (item.get(SUPPLIER_PART_NUMBERS) or "") != wanted:
			frappe.db.set_value(ITEM, item["name"], SUPPLIER_PART_NUMBERS, wanted, update_modified=False)
			written.append(item["name"])
	return written


def add_search_field() -> bool:
	"""Adds `supplier_part_numbers` to the Item's search fields once. Returns True when it wrote.
	After the first run it never adds it again, so a user who removes it in Customize Form keeps it removed."""
	if frappe.db.get_default(SEARCH_FIELD_ADDED):
		return False
	frappe.db.set_default(SEARCH_FIELD_ADDED, "1")
	current = current_search_fields()
	if SUPPLIER_PART_NUMBERS in split_fields(current):
		return False
	kept = current.strip().rstrip(",").rstrip()
	value = f"{kept},{SUPPLIER_PART_NUMBERS}" if kept else SUPPLIER_PART_NUMBERS
	ensure_document(
		PROPERTY_SETTER,
		SEARCH_FIELDS_SETTER,
		{
			"doc_type": ITEM,
			"doctype_or_field": "DocType",
			"property": SEARCH_FIELDS,
			"property_type": "Data",
			"value": value,
		},
	)
	return True


def current_search_fields() -> str:
	"""The search fields the site uses now: a Property Setter's value, else the Item DocType's own."""
	setter = frappe.db.get_value(PROPERTY_SETTER, SEARCH_FIELDS_SETTER, "value")
	if setter is not None:
		return setter
	return frappe.db.get_value("DocType", ITEM, SEARCH_FIELDS) or ""


def split_fields(search_fields: str) -> list[str]:
	"""Frappe reads the list as comma-separated names with the spaces around each one dropped."""
	return [name.strip() for name in search_fields.split(",") if name.strip()]
