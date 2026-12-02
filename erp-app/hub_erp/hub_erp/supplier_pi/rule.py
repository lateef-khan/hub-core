# License: MIT
"""The PI check rule: what a PI line says, compared with the price list and with the Purchase Order.

Plain functions with no framework in them, so the check (`check.py`) and the tests use the same rule.
"""

from hub_erp.supplier_pi.types.line_check import LineCheck

MATCH = "Match"
PRICE_WITHIN_TOLERANCE = "Price within tolerance"
PRICE_OVER_TOLERANCE = "Price over tolerance"
QTY_DIFFERS = "Qty differs from the PO"
NOT_ON_PO = "Not on PO"
MISSING_ON_PI = "Missing on PI"

RESULTS = (MATCH, PRICE_WITHIN_TOLERANCE, PRICE_OVER_TOLERANCE, QTY_DIFFERS, NOT_ON_PO, MISSING_ON_PI)

ACCEPT = "Accept"
ADD_TO_PO = "Add to PO"
REMOVE_FROM_PO = "Remove from PO"
ASK_SUPPLIER = "Ask supplier"

DECISIONS = (ACCEPT, ADD_TO_PO, REMOVE_FROM_PO, ASK_SUPPLIER)

# What a person may decide for a result. Match and Price within tolerance need no decision: they are accepted
# by themselves.
DECISIONS_FOR_RESULT = {
	PRICE_OVER_TOLERANCE: (ACCEPT, ASK_SUPPLIER),
	QTY_DIFFERS: (ACCEPT, ASK_SUPPLIER),
	NOT_ON_PO: (ADD_TO_PO, ASK_SUPPLIER),
	MISSING_ON_PI: (REMOVE_FROM_PO, ASK_SUPPLIER),
}

# The precision of a Float field in the database. A percent is rounded to it so that 105 against a list rate
# of 100 is exactly 5 percent and not 5.000000000000004.
FLOAT_PRECISION = 9


def check_line(
	rate: float,
	list_rate: float | None,
	qty: float,
	po_qty: float | None,
	has_po: bool,
	tolerance: float,
) -> LineCheck:
	"""The check of one PI line.

	`list_rate` is the price list's rate (None: it has none). `po_qty` is the PO's quantity of this item, in the
	PI line's unit, and None when the PO has no line for it; `has_po` is False for a PI checked with no PO, which
	has no PO quantity to compare. `tolerance` is a percent, either way.

	A line is the first of these that fits: Not on PO, Qty differs from the PO, Price over tolerance (also
	when there is no list rate to compare with, because then a person must say whether the price stands),
	Price within tolerance, Match.
	"""
	change_pct = None
	if list_rate:
		change_pct = round((rate - list_rate) / list_rate * 100, FLOAT_PRECISION)
	result = _result(change_pct, qty, po_qty, has_po, tolerance)
	return LineCheck(list_rate=list_rate, change_pct=change_pct, result=result)


def _result(
	change_pct: float | None, qty: float, po_qty: float | None, has_po: bool, tolerance: float
) -> str:
	if has_po and po_qty is None:
		return NOT_ON_PO
	if has_po and round(qty - po_qty, FLOAT_PRECISION) != 0:
		return QTY_DIFFERS
	if change_pct is None or abs(change_pct) > tolerance:
		return PRICE_OVER_TOLERANCE
	if change_pct == 0:
		return MATCH
	return PRICE_WITHIN_TOLERANCE


def kept_decision(result: str, decision: str | None) -> str:
	"""The decision a line keeps after a check: the one the person made when it still fits the line's result,
	else none."""
	return decision if decision in DECISIONS_FOR_RESULT.get(result, ()) else ""
