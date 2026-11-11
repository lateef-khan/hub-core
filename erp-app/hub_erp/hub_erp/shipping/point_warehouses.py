# License: MIT
"""A point's warehouse on the draft Sales Order (docs/fulfillment-points.md).

A Fulfillment Point may name a Warehouse, the place its stock is picked from. On each save of a draft Sales Order
(`validate`, after the lines have their points, `fulfillment_points.py`), each stock line takes the warehouse of its
own point, as Odoo's click and collect puts the store warehouse on the order. So the line's stock is reserved and
picked there. A line with no point, a point with no warehouse, a service line and a drop ship line keep their own
warehouse. The order's own Set Source Warehouse (`set_warehouse`) follows when every stock line ends in one warehouse;
with lines in two, it is left as it is, as no one warehouse is the order's.

A submitted order is left alone: its stock is reserved where the lines say.
"""

import frappe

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
	filled = False
	for row in stock_lines:
		warehouse = point_warehouse(row.get(POINT_FIELD))
		if warehouse:
			row.warehouse = warehouse
			filled = True

	warehouses = {row.warehouse for row in stock_lines}
	if filled and len(warehouses) == 1:
		doc.set_warehouse = warehouses.pop()


def point_warehouse(point: str | None) -> str | None:
	"""The point's warehouse, or None for no point or a point with none."""
	if not point:
		return None

	return frappe.db.get_value(FULFILLMENT_POINT, point, "warehouse", cache=True) or None
