# License: MIT
"""The Item Reorder row the usage job keeps on each stock item: ERPNext's own reorder rule, filled in.

ERPNext reorders an item when its stock in `warehouse_group` falls to `warehouse_reorder_level`, and it
orders `warehouse_reorder_qty`. This module keeps one such row per enabled stock item with the level and
quantity the usage rule works out (`rule.py`). The row is told apart from the rows a user adds by its
`warehouse_group` (the stock warehouse) and its `material_request_type` (Purchase). Any other row is never
touched. Stock Settings' `auto_indent` is not changed.

A row is written straight to the database, not by saving the Item, so the row has to meet what the Item's
own `validate` asks of it: its `warehouse` is a shelf inside the `warehouse_group`, and no other row has the
same warehouse and request type. An item with no such shelf, or whose shelf another row already uses, gets
no row.
"""

import frappe

from hub_erp.usage.rule import FLOAT_PRECISION
from hub_erp.usage.types.item_usage import ItemUsage
from hub_erp.usage.types.stock_warehouse import StockWarehouse

ITEM = "Item"
ITEM_REORDER = "Item Reorder"
REORDER_LEVELS = "reorder_levels"
PURCHASE = "Purchase"


def sync_reorder_rows(stock_warehouse: StockWarehouse, usages: dict[str, ItemUsage]) -> set[str]:
	"""Brings each item's managed row to its usage. Returns the items whose rows it wrote."""
	shelves = _shelves(stock_warehouse)
	fallback_shelf = frappe.db.get_single_value("Stock Settings", "default_warehouse")
	item_shelves = _item_default_shelves(stock_warehouse.company)
	rows = _rows_by_item()
	written = set()
	for item, usage in usages.items():
		shelf = next((w for w in (item_shelves.get(item), fallback_shelf) if w in shelves), None)
		if shelf is None:
			continue
		item_rows = rows.get(item, [])
		managed = next(
			(
				row
				for row in item_rows
				if row.warehouse_group == stock_warehouse.name and row.material_request_type == PURCHASE
			),
			None,
		)
		taken = any(
			row is not managed and row.warehouse == shelf and row.material_request_type == PURCHASE
			for row in item_rows
		)
		if taken:
			continue
		values = {
			"warehouse": shelf,
			"warehouse_reorder_level": round(usage.reorder_level, FLOAT_PRECISION),
			"warehouse_reorder_qty": round(usage.reorder_qty, FLOAT_PRECISION),
		}
		if managed is None:
			_insert_row(item, item_rows, stock_warehouse.name, values)
		elif _changed(managed, values):
			frappe.db.set_value(ITEM_REORDER, managed.name, values, update_modified=False)
		else:
			continue
		frappe.clear_document_cache(ITEM, item)
		written.add(item)
	return written


def _shelves(stock_warehouse: StockWarehouse) -> set[str]:
	"""The enabled warehouses, that are not groups, inside the stock warehouse."""
	return set(
		frappe.get_all(
			"Warehouse",
			filters={
				"is_group": 0,
				"disabled": 0,
				"lft": [">=", stock_warehouse.lft],
				"rgt": ["<=", stock_warehouse.rgt],
			},
			pluck="name",
		)
	)


def _item_default_shelves(company: str) -> dict[str, str]:
	"""Each item's default warehouse for the company, from the Item Defaults table."""
	rows = frappe.get_all(
		"Item Default",
		filters={"company": company, "default_warehouse": ["is", "set"]},
		fields=["parent", "default_warehouse"],
		parent_doctype=ITEM,
	)
	return {row.parent: row.default_warehouse for row in rows}


def _rows_by_item() -> dict[str, list]:
	rows = frappe.get_all(
		ITEM_REORDER,
		filters={"parentfield": REORDER_LEVELS},
		fields=[
			"name",
			"parent",
			"idx",
			"warehouse_group",
			"warehouse",
			"material_request_type",
			"warehouse_reorder_level",
			"warehouse_reorder_qty",
		],
		parent_doctype=ITEM,
		order_by="idx",
	)
	by_item: dict[str, list] = {}
	for row in rows:
		by_item.setdefault(row.parent, []).append(row)
	return by_item


def _changed(row, values: dict) -> bool:
	return any(
		(round(row.get(field) or 0, FLOAT_PRECISION) if isinstance(value, float) else row.get(field)) != value
		for field, value in values.items()
	)


def _insert_row(item: str, item_rows: list, warehouse_group: str, values: dict) -> None:
	frappe.get_doc(
		{
			"doctype": ITEM_REORDER,
			"parent": item,
			"parenttype": ITEM,
			"parentfield": REORDER_LEVELS,
			"idx": max((row.idx for row in item_rows), default=0) + 1,
			"warehouse_group": warehouse_group,
			"material_request_type": PURCHASE,
			**values,
		}
	).db_insert()
