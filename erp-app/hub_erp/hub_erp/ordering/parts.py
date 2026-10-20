# License: MIT
"""Reads what the order rule (`rule.py`) needs from the site: the parts of a Supplier Group, and the stock of every part.

The parts are the enabled stock Items whose default supplier, in the Item Defaults table of the stock
warehouse's company, is an enabled supplier of the group. A retiring part (Allow Purchase off) and a part
past its End of Life are left out: ERPNext refuses to put either on a Purchase Order, which would roll back the
whole group's drafts (see `retiring/rule.py`). Each part's order point and quantity are the
numbers in the Item's own Item Reorder row: the row with request type Purchase and a warehouse inside the stock
warehouse, the lowest `idx` first. The numbers are the user's own (reorder mode "ERPNext default") or the ones the
usage job keeps (`usage/reorder.py`, mode "Monthly usage"); this module reads the row and does not care which. A part without such a row
has no shelf to order for, and is left out.

All stock is added up over the stock warehouse and the warehouses under it (`lft` and `rgt` of the Warehouse
tree), so the shelves count as one.
"""

from dataclasses import replace

import frappe
from frappe.utils import getdate, nowdate

from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.retiring.rule import is_orderable
from hub_erp.usage.types.stock_warehouse import StockWarehouse

ITEM = "Item"
REORDER_LEVELS = "reorder_levels"
PURCHASE = "Purchase"

# `%(name)s` parameters only, as in `usage/outflows.py`.
PARTS_QUERY = """
SELECT
	item.name AS item_code,
	item.stock_uom AS stock_uom,
	item.min_order_qty AS item_min_order_qty,
	item.is_purchase_item AS is_purchase_item,
	item.end_of_life AS end_of_life,
	item_default.default_supplier AS supplier
FROM `tabItem` item
INNER JOIN `tabItem Default` item_default
	ON item_default.parent = item.name AND item_default.parenttype = 'Item'
INNER JOIN `tabSupplier` supplier ON supplier.name = item_default.default_supplier
WHERE item.is_stock_item = 1
	AND item.disabled = 0
	AND item.has_variants = 0
	AND item_default.company = %(company)s
	AND supplier.disabled = 0
	AND supplier.supplier_group = %(group)s
"""

REORDER_QUERY = """
SELECT
	reorder.parent AS item_code,
	reorder.warehouse AS warehouse,
	reorder.warehouse_reorder_level AS level,
	reorder.warehouse_reorder_qty AS quantity
FROM `tabItem Reorder` reorder
INNER JOIN `tabWarehouse` warehouse ON warehouse.name = reorder.warehouse
WHERE reorder.parenttype = 'Item'
	AND reorder.parentfield = 'reorder_levels'
	AND reorder.material_request_type = 'Purchase'
	AND warehouse.lft >= %(lft)s
	AND warehouse.rgt <= %(rgt)s
ORDER BY reorder.parent, reorder.idx
"""

BIN_QUERY = """
SELECT
	bin.item_code AS item_code,
	SUM(bin.actual_qty) AS actual,
	SUM(bin.reserved_qty) AS reserved,
	SUM(bin.ordered_qty) AS ordered,
	SUM(bin.indented_qty) AS indented
FROM `tabBin` bin
INNER JOIN `tabWarehouse` warehouse ON warehouse.name = bin.warehouse
WHERE warehouse.lft >= %(lft)s AND warehouse.rgt <= %(rgt)s
GROUP BY bin.item_code
"""

# A line that came from a Material Request has `material_request_item` set. Its quantity is in the Bin's
# `indented_qty` until the Purchase Order is submitted, so only the other draft lines are added here.
DRAFT_ORDERS_QUERY = """
SELECT line.item_code AS item_code, SUM(line.stock_qty) AS quantity
FROM `tabPurchase Order Item` line
INNER JOIN `tabPurchase Order` purchase_order ON purchase_order.name = line.parent
INNER JOIN `tabWarehouse` warehouse ON warehouse.name = line.warehouse
WHERE purchase_order.docstatus = 0
	AND COALESCE(line.material_request_item, '') = ''
	AND warehouse.lft >= %(lft)s AND warehouse.rgt <= %(rgt)s
GROUP BY line.item_code
"""


def read_parts(group: str, stock_warehouse: StockWarehouse) -> list[OrderPart]:
	"""The parts of the group's suppliers that have an Item Reorder row to order for."""
	place = {"lft": stock_warehouse.lft, "rgt": stock_warehouse.rgt}
	today = getdate(nowdate())
	rows = [
		row
		for row in frappe.db.sql(
			PARTS_QUERY, {"company": stock_warehouse.company, "group": group}, as_dict=True
		)
		if is_orderable(row["is_purchase_item"], row["end_of_life"], today)
	]
	if not rows:
		return []
	reorder = {}
	for row in frappe.db.sql(REORDER_QUERY, place, as_dict=True):
		reorder.setdefault(row["item_code"], row)
	supplier_min_qty = {
		(row.parent, row.supplier): row.min_order_qty
		for row in frappe.get_all(
			"Item Supplier",
			filters={"parent": ["in", [row["item_code"] for row in rows]]},
			fields=["parent", "supplier", "min_order_qty"],
			parent_doctype=ITEM,
		)
	}
	whole_uoms = set(frappe.get_all("UOM", filters={"must_be_whole_number": 1}, pluck="name"))
	return [
		OrderPart(
			item_code=row["item_code"],
			supplier=row["supplier"],
			warehouse=reorder[row["item_code"]]["warehouse"],
			order_point=float(reorder[row["item_code"]]["level"] or 0),
			reorder_qty=float(reorder[row["item_code"]]["quantity"] or 0),
			min_qty=max(
				float(row["item_min_order_qty"] or 0),
				float(supplier_min_qty.get((row["item_code"], row["supplier"])) or 0),
			),
			must_be_whole=row["stock_uom"] in whole_uoms,
		)
		for row in rows
		if row["item_code"] in reorder
	]


def read_stock_levels(stock_warehouse: StockWarehouse) -> dict[str, StockLevels]:
	"""The stock of every item that has a Bin or a draft Purchase Order line in the stock warehouse."""
	place = {"lft": stock_warehouse.lft, "rgt": stock_warehouse.rgt}
	levels = {
		row["item_code"]: StockLevels(
			actual=float(row["actual"] or 0),
			reserved=float(row["reserved"] or 0),
			ordered=float(row["ordered"] or 0),
			indented=float(row["indented"] or 0),
		)
		for row in frappe.db.sql(BIN_QUERY, place, as_dict=True)
	}
	for row in frappe.db.sql(DRAFT_ORDERS_QUERY, place, as_dict=True):
		item_code = row["item_code"]
		levels[item_code] = replace(
			levels.get(item_code, StockLevels()), on_draft_orders=float(row["quantity"] or 0)
		)
	return levels
