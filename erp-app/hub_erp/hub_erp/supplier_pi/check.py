# License: MIT
"""The PI check: each line of a supplier's PI, on a Supplier Quotation, against the price list and the PO.

A Supplier Quotation with a `purchase_order` is a supplier's PI (`quotation_number` is the PI number and
`transaction_date` the PI date). Every save of it fills the check columns of its lines (`rule.py`):

- `list_rate`, `change_pct`: the price list's rate and how far the line's rate is from it (`price.py`);
- `po_qty`: the PO's quantity of the item, in the line's unit;
- `result`: Match, Price within tolerance, Price over tolerance, Qty differs from the PO or Not on PO.
  The tolerance is Buying Settings' `pi_price_tolerance`;
- `decision`: left to the person. A decision that does not fit the new result is cleared.

An item of the PO that the PI has no line for gets a line of its own, with quantity 0 and the result
Missing on PI, so that a person decides about it too. The line goes away by itself once the PI has the item.
The same item on several lines of the PI, or of the PO, is counted as one: its quantities add up.
"""

from collections import defaultdict

import frappe
from frappe.utils import flt

from hub_erp.purchasing.settings import DEFAULT_PI_PRICE_TOLERANCE
from hub_erp.supplier_pi import rule
from hub_erp.supplier_pi.price import list_rates

PURCHASE_ORDER = "Purchase Order"
BUYING_SETTINGS = "Buying Settings"
# The check columns of a line (`custom_fields.py`), and what each holds when the line has not been checked.
CHECK_COLUMNS = {"po_qty": 0, "list_rate": 0, "change_pct": 0, "result": "", "decision": ""}


def is_placeholder(row) -> bool:
	"""True for a line the check added for an item of the PO that the PI lacks."""
	return row.get("result") == rule.MISSING_ON_PI and not flt(row.get("qty"))


def check_against_po(doc) -> None:
	"""Fills the check columns of `doc`'s lines, and keeps one Missing on PI line for each item the PI lacks."""
	po = _purchase_order(doc)
	po_qty = _stock_qty_by_item(po.items)
	lines = [row for row in doc.items if not is_placeholder(row) and row.item_code]
	pi_qty = _stock_qty_by_item(lines)
	tolerance = _tolerance()
	for row, list_rate in zip(lines, list_rates(doc, lines), strict=True):
		on_po = po_qty.get(row.item_code)
		check = rule.check_line(flt(row.rate), list_rate, pi_qty[row.item_code], on_po, True, tolerance)
		_write(row, check.result, check.list_rate, check.change_pct, _in_row_unit(row, on_po))
	_sync_missing_lines(doc, po, po_qty, pi_qty)


def clear_check(doc) -> None:
	"""A quotation with no PO is not a PI: takes the check off its lines, and the lines the check added."""
	for row in [row for row in doc.items if is_placeholder(row)]:
		doc.remove(row)
	_renumber(doc)
	for row in doc.items:
		for column, empty in CHECK_COLUMNS.items():
			if row.get(column) != empty:
				row.set(column, empty)


def _purchase_order(doc):
	po = frappe.get_doc(PURCHASE_ORDER, doc.purchase_order)
	if po.supplier != doc.supplier:
		frappe.throw(
			frappe._("Purchase Order {0} is for supplier {1}, not {2}.").format(
				po.name, po.supplier, doc.supplier
			)
		)
	return po


def _tolerance() -> float:
	"""Buying Settings' PI price tolerance in percent; the default while nobody has saved one."""
	value = frappe.db.get_single_value(BUYING_SETTINGS, "pi_price_tolerance")
	return DEFAULT_PI_PRICE_TOLERANCE if value is None else flt(value)


def _stock_qty_by_item(rows) -> dict[str, float]:
	"""The quantity of each item over `rows`, in the item's stock unit, so lines in other units add up."""
	totals: dict[str, float] = defaultdict(float)
	for row in rows:
		totals[row.item_code] += flt(row.qty) * (flt(row.conversion_factor) or 1)
	return dict(totals)


def _in_row_unit(row, stock_qty: float | None) -> float:
	return flt(stock_qty) / (flt(row.conversion_factor) or 1)


def _write(row, result: str, list_rate: float | None, change_pct: float | None, po_qty: float) -> None:
	row.po_qty = po_qty
	row.list_rate = flt(list_rate)
	row.change_pct = flt(change_pct)
	row.result = result
	row.decision = rule.kept_decision(result, row.get("decision"))


def _sync_missing_lines(doc, po, po_qty: dict[str, float], pi_qty: dict[str, float]) -> None:
	missing = {item: qty for item, qty in po_qty.items() if item not in pi_qty}
	for row in [row for row in doc.items if is_placeholder(row) and row.item_code not in missing]:
		doc.remove(row)
	have = {row.item_code for row in doc.items if is_placeholder(row)}
	for po_row in po.items:
		if po_row.item_code in missing and po_row.item_code not in have:
			doc.append("items", _missing_line(po_row))
			have.add(po_row.item_code)
	_renumber(doc)
	for row in doc.items:
		if is_placeholder(row):
			_write(row, rule.MISSING_ON_PI, None, None, _in_row_unit(row, missing[row.item_code]))


def _missing_line(po_row) -> dict:
	"""A line for an item of the PO that the PI lacks: the PO line's item and unit, nothing ordered or priced."""
	return {
		"item_code": po_row.item_code,
		"item_name": po_row.item_name,
		"description": po_row.description,
		"uom": po_row.uom,
		"stock_uom": po_row.stock_uom,
		"conversion_factor": po_row.conversion_factor,
		"qty": 0,
		"stock_qty": 0,
		"price_list_rate": 0,
		"rate": 0,
		"base_rate": 0,
		"base_amount": 0,
		"result": rule.MISSING_ON_PI,
	}


def _renumber(doc) -> None:
	for index, row in enumerate(doc.items, 1):
		row.idx = index
