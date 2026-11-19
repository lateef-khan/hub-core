# License: MIT
"""A point's warehouse on the draft Sales Order (docs/erp-app/fulfillment-points.md).

A Fulfillment Point may name a Warehouse, the place its stock is picked from. On each save of a draft Sales Order
(`validate`, after the lines have their points, `fulfillment_points.py`), each stock line takes the warehouse of its
own point, as Odoo's click and collect puts the store warehouse on the order. So the line's stock is reserved and
picked there. A line with no point, a point with no warehouse, a service line and a drop ship line keep their own
warehouse. The order's own Set Source Warehouse (`set_warehouse`) follows when every stock line ends in one warehouse;
with lines in two, it is left as it is, as no one warehouse is the order's.

A line that moves from a point with a warehouse to a point with none, and still has the old point's warehouse, gets back
the warehouse ERPNext gives a new line: the item's (or its group's or brand's) default, else Stock Settings' default
when it is of the order's company. The order's
Set Source Warehouse does the same when no stock line is left in the old point's warehouse. A warehouse a person changed
stays.

A submitted order is left alone: its stock is reserved where the lines say.
"""

import frappe
from erpnext.setup.doctype.brand.brand import get_brand_defaults
from erpnext.setup.doctype.item_group.item_group import get_item_group_defaults
from erpnext.stock.doctype.item.item import get_item_defaults

from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, POINT_FIELD
from hub_erp.shipping.orders import is_stock_item


def fill_warehouses(doc, method=None) -> None:
	"""Sales Order `validate`."""
	if doc.docstatus != 0:
		return

	stock_lines = [
		row
		for row in doc.get("items") or []
		if not row.get("delivered_by_supplier") and is_stock_item(row.item_code)
	]
	before = doc.get_doc_before_save()
	old_points = {row.name: row.get(POINT_FIELD) for row in (before.get("items") or [])} if before else {}
	left = set()
	changed = False
	for row in stock_lines:
		warehouse = point_warehouse(row.get(POINT_FIELD))
		if warehouse:
			row.warehouse = warehouse
			changed = True
			continue

		old = point_warehouse(old_points.get(row.name))
		if old and row.warehouse == old:
			row.warehouse = erpnext_warehouse(row.item_code, doc.company) or old
			left.add(old)
			changed = True

	warehouses = {row.warehouse for row in stock_lines}
	if changed and len(warehouses) == 1:
		doc.set_warehouse = warehouses.pop()
	elif doc.get("set_warehouse") in left - warehouses:
		doc.set_warehouse = ""


def erpnext_warehouse(item_code: str, company: str) -> str | None:
	"""The warehouse ERPNext gives a new line of the item: its item, item group or brand default, else the default of Stock Settings when that warehouse is of the company (Company has no such field in v16), as ERPNext's get_item_warehouse does."""
	for defaults_of in (get_item_defaults, get_item_group_defaults, get_brand_defaults):
		warehouse = defaults_of(item_code, company).get("default_warehouse")
		if warehouse:
			return warehouse

	warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
	if warehouse and frappe.db.exists("Warehouse", {"name": warehouse, "company": company}):
		return warehouse

	return None


def point_warehouse(point: str | None) -> str | None:
	"""The point's warehouse, or None for no point or a point with none."""
	if not point:
		return None

	return frappe.db.get_value(FULFILLMENT_POINT, point, "warehouse", cache=True) or None
