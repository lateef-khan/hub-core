# License: MIT
"""The Item Reorder row the usage job keeps on each stock item: ERPNext's own reorder rule, filled in.

ERPNext reorders an item when its stock in `warehouse_group` falls to `warehouse_reorder_level`, and it
orders `warehouse_reorder_qty`. This module keeps one such row per enabled stock item with the level and
quantity the usage rule works out (`rule.py`). Every row with request type Purchase whose `warehouse` is
inside the stock warehouse belongs to the job. The job keeps one of them per item, on the item's shelf: it
moves and updates the row with the lowest `idx` in place, deletes the others, and makes one when there is
none. A row of another request type, or for a warehouse outside the stock warehouse, is never touched, so
a user who wants their own numbers uses one of those. The job keeps these rows only in the reorder mode
"Monthly usage" (`job.py`). Stock Settings' `auto_indent` is not changed.

A row is written straight to the database, not by saving the Item, so the row has to meet what the Item's
own `validate` asks of it: its `warehouse` is a shelf inside the `warehouse_group`. An item with no such
shelf gets no row, and its rows are left as they are.
"""

import frappe

from hub_erp.usage.rule import FLOAT_PRECISION
from hub_erp.usage.types.item_usage import ItemUsage
from hub_erp.usage.types.stock_warehouse import StockWarehouse

ITEM = "Item"
ITEM_REORDER = "Item Reorder"
REORDER_LEVELS = "reorder_levels"
PURCHASE = "Purchase"


def sync_reorder_rows(
	stock_warehouse: StockWarehouse,
	usages: dict[str, ItemUsage],
	retiring: frozenset[str] | set[str] = frozenset(),
) -> set[str]:
	"""Brings each item's Purchase row in the stock warehouse to its usage, and deletes the rows of the
	`retiring` items. Returns the items it wrote."""
	inside, shelves = _warehouses(stock_warehouse)
	fallback_shelf = frappe.db.get_single_value("Stock Settings", "default_warehouse")
	item_shelves = _item_default_shelves(stock_warehouse.company)
	rows = _rows_by_item()
	written = set()
	for item in retiring:
		owned = _owned_rows(rows.get(item, []), inside)
		for row in owned:
			frappe.db.delete(ITEM_REORDER, {"name": row.name})
		if owned:
			frappe.clear_document_cache(ITEM, item)
			written.add(item)
	for item, usage in usages.items():
		shelf = next((w for w in (item_shelves.get(item), fallback_shelf) if w in shelves), None)
		if shelf is None:
			continue
		item_rows = rows.get(item, [])
		owned = _owned_rows(item_rows, inside)
		values = {
			"warehouse_group": stock_warehouse.name,
			"warehouse": shelf,
			"warehouse_reorder_level": round(usage.reorder_level, FLOAT_PRECISION),
			"warehouse_reorder_qty": round(usage.reorder_qty, FLOAT_PRECISION),
		}
		extras = owned[1:]
		for extra in extras:
			frappe.db.delete(ITEM_REORDER, {"name": extra.name})
		if not owned:
			_insert_row(item, item_rows, values)
		elif _changed(owned[0], values):
			frappe.db.set_value(ITEM_REORDER, owned[0].name, values, update_modified=False)
		elif not extras:
			continue
		frappe.clear_document_cache(ITEM, item)
		written.add(item)
	return written


def _warehouses(stock_warehouse: StockWarehouse) -> tuple[set[str], set[str]]:
	"""Every warehouse inside the stock warehouse, and the shelves among them: enabled and not groups."""
	warehouses = frappe.get_all(
		"Warehouse",
		filters={"lft": [">=", stock_warehouse.lft], "rgt": ["<=", stock_warehouse.rgt]},
		fields=["name", "is_group", "disabled"],
	)
	return (
		{w.name for w in warehouses},
		{w.name for w in warehouses if not w.is_group and not w.disabled},
	)


def _owned_rows(item_rows: list, inside: set[str]) -> list:
	"""The item's rows that belong to the job: request type Purchase, in a warehouse inside the stock warehouse."""
	return [row for row in item_rows if row.material_request_type == PURCHASE and row.warehouse in inside]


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


def _insert_row(item: str, item_rows: list, values: dict) -> None:
	frappe.get_doc(
		{
			"doctype": ITEM_REORDER,
			"parent": item,
			"parenttype": ITEM,
			"parentfield": REORDER_LEVELS,
			"idx": max((row.idx for row in item_rows), default=0) + 1,
			"material_request_type": PURCHASE,
			**values,
		}
	).db_insert()
