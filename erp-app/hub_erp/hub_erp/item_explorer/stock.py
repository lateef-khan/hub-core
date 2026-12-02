# License: MIT
"""The stock columns: what each part has in the warehouse and the warehouses under it, added up.

The numbers are the ERP's Bin quantities, read the way the order rule reads them (`ordering/parts.py`), but only
for the parts on the grid. Stock is `actual_qty`, Reserved is `reserved_qty` (customer Sales Orders not yet
delivered), On Order is `ordered_qty` (submitted Purchase Orders not yet received; drafts are not counted).
"""

import frappe

from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.purchasing.settings import BUYING_SETTINGS
from hub_erp.usage.types.stock_warehouse import StockWarehouse

# `%(name)s` parameters only, as in `ordering/parts.py`. A NULL `lft` counts every warehouse.
BINS_IN_WAREHOUSE = """
FROM `tabBin` bin
INNER JOIN `tabWarehouse` warehouse ON warehouse.name = bin.warehouse
WHERE bin.item_code IN %(item_codes)s
	AND (%(lft)s IS NULL OR (warehouse.lft >= %(lft)s AND warehouse.rgt <= %(rgt)s))
GROUP BY bin.item_code
"""

BIN_QUERY = (
	"""
SELECT
	bin.item_code AS item_code,
	SUM(bin.actual_qty) AS actual,
	SUM(bin.reserved_qty) AS reserved,
	SUM(bin.ordered_qty) AS ordered,
	SUM(bin.indented_qty) AS indented"""
	+ BINS_IN_WAREHOUSE
)

VALUATION_QUERY = (
	"""
SELECT
	bin.item_code AS item_code,
	SUM(bin.actual_qty) AS actual,
	SUM(bin.actual_qty * bin.valuation_rate) AS stock_value,
	AVG(bin.valuation_rate) AS average_rate"""
	+ BINS_IN_WAREHOUSE
)


def resolve_warehouse(chosen: str) -> StockWarehouse | None:
	"""The warehouse to count stock in: the chosen one, else the Buying Settings stock warehouse.
	None counts every warehouse (nothing chosen and no setting)."""
	name = chosen or frappe.db.get_single_value(BUYING_SETTINGS, "stock_warehouse")
	if not name:
		return None
	place = frappe.db.get_value("Warehouse", name, ["company", "lft", "rgt"])
	return StockWarehouse(name=name, company=place[0], lft=place[1], rgt=place[2]) if place else None


def read_stock_levels(item_codes: list[str], warehouse: StockWarehouse | None) -> dict[str, StockLevels]:
	"""The stock of each part that has a Bin in the warehouse. A part with none is not in the result."""
	if not item_codes:
		return {}
	return {
		row["item_code"]: StockLevels(
			actual=float(row["actual"] or 0),
			reserved=float(row["reserved"] or 0),
			ordered=float(row["ordered"] or 0),
			indented=float(row["indented"] or 0),
		)
		for row in frappe.db.sql(BIN_QUERY, _place(item_codes, warehouse), as_dict=True)
	}


def read_valuation_rates(item_codes: list[str], warehouse: StockWarehouse | None) -> dict[str, float]:
	"""The valuation rate of each part over its Bins in the warehouse, weighted by the stock of each Bin. With no stock
	(the stock adds up to 0) it is the plain average of the Bins' rates. A part with no Bin, or a rate of 0, is not in
	the result."""
	if not item_codes:
		return {}
	found = {}
	for row in frappe.db.sql(VALUATION_QUERY, _place(item_codes, warehouse), as_dict=True):
		actual = float(row["actual"] or 0)
		rate = float(row["stock_value"] or 0) / actual if actual else float(row["average_rate"] or 0)
		if rate:
			found[row["item_code"]] = rate
	return found


def _place(item_codes: list[str], warehouse: StockWarehouse | None) -> dict:
	return {
		"item_codes": tuple(item_codes),
		"lft": warehouse.lft if warehouse else None,
		"rgt": warehouse.rgt if warehouse else None,
	}


def back_order(levels: StockLevels) -> float:
	"""The customer orders that the stock on hand cannot fill now."""
	return max(0.0, levels.reserved - levels.actual)
