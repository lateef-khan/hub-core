# License: MIT
"""A Sales Order cannot take more of a retiring part than the stock that is free.

A retiring part is an Item with Allow Purchase off (see `rule.py`). Nothing can be bought to fill an
order for it, so an order past the stock would wait for ever. The Sales Order's `validate` hook refuses such
a line, on save and on submit; the `before_update_after_submit` hook refuses what ERPNext's Update Items adds
past the stock. The free stock of a line is what ERPNext's Bin holds in the line's own
warehouse: `actual_qty` - `reserved_qty`, the quantity other Sales Orders have not yet delivered.
"""

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.retiring.rule import QUANTITY_PRECISION, shortfalls
from hub_erp.retiring.types.order_line import OrderLine
from hub_erp.retiring.types.shortfall import Shortfall

ITEM = "Item"
BIN = "Bin"


def refuse_retiring_parts_beyond_stock(doc, method=None) -> None:
	"""The `validate` hook of Sales Order: throws when a line takes more of a retiring part than is free.

	A line with no warehouse, or one that a supplier delivers, takes no stock."""
	lines = _retiring_lines(doc, _stock_quantity)
	if lines:
		_refuse_shortfalls(lines, _free_stock(lines))


def refuse_added_retiring_parts_beyond_stock(doc, method=None) -> None:
	"""The `before_update_after_submit` hook of Sales Order (ERPNext's Update Items): throws when the lines take
	more of a retiring part than is free, plus what the order already reserves.

	The Bin's `reserved_qty` holds the order's own undelivered quantity from before the save, so that quantity
	is free for the order. A lowered or unchanged line always passes."""
	lines = _retiring_lines(doc, _undelivered_quantity)
	if not lines:
		return
	free = _free_stock(lines)
	reserved = _reserved_by(doc.get_doc_before_save())
	available = {
		pair: max(free.get(pair, 0.0), 0.0) + reserved.get(pair, 0.0)
		for pair in {(line.item_code, line.warehouse) for line in lines}
	}
	_refuse_shortfalls(lines, available)


def _stock_rows(doc) -> list:
	return [
		row
		for row in (doc.get("items") if doc else None) or []
		if row.item_code and row.warehouse and not row.delivered_by_supplier
	]


def _retiring_lines(doc, quantity) -> list[OrderLine]:
	rows = _stock_rows(doc)
	if not rows:
		return []
	retiring = set(
		frappe.get_all(
			ITEM,
			filters={
				"name": ["in", sorted({row.item_code for row in rows})],
				"is_purchase_item": 0,
				"is_stock_item": 1,
			},
			pluck="name",
		)
	)
	return [
		OrderLine(row.idx, row.item_code, row.warehouse, quantity(row))
		for row in rows
		if row.item_code in retiring
	]


def _refuse_shortfalls(lines: list[OrderLine], available: dict[tuple[str, str], float]) -> None:
	short = shortfalls(lines, available)
	if short:
		frappe.throw(_message(short), title=_("Retiring part beyond stock"))


def _stock_quantity(row) -> float:
	"""ERPNext fills `stock_qty` in its own `validate`, which runs before this hook."""
	return flt(row.stock_qty) or flt(row.qty) * flt(row.conversion_factor or 1)


def _undelivered_quantity(row) -> float:
	"""What the line still reserves in the stock UOM, as ERPNext counts it in the Bin's `reserved_qty`."""
	return max(flt(row.qty) - flt(row.delivered_qty), 0.0) * flt(row.conversion_factor or 1)


def _reserved_by(doc) -> dict[tuple[str, str], float]:
	reserved: dict[tuple[str, str], float] = {}
	for row in _stock_rows(doc):
		pair = (row.item_code, row.warehouse)
		reserved[pair] = reserved.get(pair, 0.0) + _undelivered_quantity(row)
	return reserved


def _free_stock(lines: list[OrderLine]) -> dict[tuple[str, str], float]:
	bins = frappe.get_all(
		BIN,
		filters={
			"item_code": ["in", sorted({line.item_code for line in lines})],
			"warehouse": ["in", sorted({line.warehouse for line in lines})],
		},
		fields=["item_code", "warehouse", "actual_qty", "reserved_qty"],
	)
	return {(row.item_code, row.warehouse): flt(row.actual_qty) - flt(row.reserved_qty) for row in bins}


def _message(short: list[Shortfall]) -> str:
	return "<br>".join(
		_(
			"{0} is a retiring part (Allow Purchase is off) and cannot be ordered beyond its stock. "
			"Row {1}: {2} ordered, {3} available in {4}."
		).format(
			frappe.bold(part.item_code),
			", ".join(str(row) for row in part.rows),
			_shown(part.ordered),
			_shown(part.available),
			part.warehouse,
		)
		for part in short
	)


def _shown(quantity: float) -> str:
	"""A quantity without a trailing `.0`."""
	return str(int(quantity)) if quantity == int(quantity) else str(round(quantity, QUANTITY_PRECISION))
