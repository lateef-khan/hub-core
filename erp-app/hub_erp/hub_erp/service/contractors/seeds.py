# License: MIT
"""The contractor setup a site starts with: the Supplier Group "Contractors" and the service Items "Visit fee" and
"Labor hour", named in Support Settings.

Each is made once, the first time its setting has never been saved, and only when ERPNext's setup has made what it
hangs under (the root Supplier Group, the Item Group "Services"). A setting the company cleared stays clear.
"""

import frappe

from hub_erp.service.contractors import settings

SUPPLIER_GROUP = "Supplier Group"
GROUP_NAME = "Contractors"
# ERPNext's setup makes this Item Group; service Items go in it.
SERVICE_ITEM_GROUP = "Services"
ITEMS = (
	(settings.VISIT_FEE_ITEM, "Visit fee", "Nos"),
	(settings.LABOR_HOUR_ITEM, "Labor hour", "Hour"),
)


def seed_contractor_setup() -> list[str]:
	"""Makes the group and the two Items and names them in Support Settings. Returns the settings it wrote."""
	written = []
	if not _saved(settings.GROUP):
		group = _group()
		if group:
			frappe.db.set_single_value(settings.SUPPORT_SETTINGS, settings.GROUP, group)
			written.append(settings.GROUP)
	for field, item_code, uom in ITEMS:
		if _saved(field):
			continue
		item = _service_item(item_code, uom)
		if item:
			frappe.db.set_single_value(settings.SUPPORT_SETTINGS, field, item)
			written.append(field)
	return written


def _saved(field: str) -> bool:
	# `tabSingles` has no `creation` column, so the read must not use the default order.
	return bool(
		frappe.db.get_value(
			"Singles", {"doctype": settings.SUPPORT_SETTINGS, "field": field}, "field", order_by=None
		)
	)


def _group() -> str | None:
	if frappe.db.exists(SUPPLIER_GROUP, GROUP_NAME):
		return GROUP_NAME
	root = frappe.get_all(SUPPLIER_GROUP, filters={"is_group": 1}, order_by="lft asc", limit=1, pluck="name")
	if not root:
		return None
	frappe.get_doc(
		{"doctype": SUPPLIER_GROUP, "supplier_group_name": GROUP_NAME, "parent_supplier_group": root[0]}
	).insert(ignore_permissions=True)
	return GROUP_NAME


def _service_item(item_code: str, uom: str) -> str | None:
	if frappe.db.exists("Item", item_code):
		return item_code
	if not frappe.db.exists("Item Group", SERVICE_ITEM_GROUP):
		return None
	item = frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_name": item_code,
			"item_group": SERVICE_ITEM_GROUP,
			"is_stock_item": 0,
			"include_item_in_manufacturing": 0,
			"is_purchase_item": 1,
			"is_sales_item": 1,
		}
	)
	if frappe.db.exists("UOM", uom):
		item.stock_uom = uom
	item.insert(ignore_permissions=True)
	return item.name
