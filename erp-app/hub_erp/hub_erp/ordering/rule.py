# License: MIT
"""The order rule of one part: how much to order now, from what it has and what is on the way.

Plain functions with no framework in them, so the job (`job.py`) and the tests use the same rule.

    available   = actual - reserved
    in_transit  = ordered + indented + draft Purchase Order lines that no Material Request is behind
    backorder   = reserved  (customer orders not yet delivered)
    uncovered   = max(0, backorder - (actual + in_transit))

A part is due when `available + in_transit` (`StockLevels.projected`) is below its order point. A backorder is therefore ordered only
when stock and what is on the way do not cover it: it drives `available + in_transit` below 0, and the order
point is never below 0. So a part with no usage (order point 0) is ordered exactly when a backorder is not
covered, and one that is covered (a backorder of 10, nothing on hand, 70 on the way, order point 60) is not.

When due, the quantity is the larger of two numbers, as in the ERP's own reorder: the Item Reorder row's quantity
(typed, or `cover_days` of usage) plus the uncovered backorder (the part that stock and what is on the way do not
cover), and what it takes to get back to the order point (`order_point - projected`). The second is the larger when
the order point is above the quantity (a long lead time and a short cover). It is raised to the supplier's minimum,
and to a whole unit when the UOM cannot be split.
"""

from math import ceil

from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.usage.rule import FLOAT_PRECISION


def quantity_to_order(part: OrderPart, levels: StockLevels) -> float:
	"""The quantity to order now, or 0 when the part is not due."""
	if round(levels.projected - part.order_point, FLOAT_PRECISION) >= 0:
		return 0.0
	quantity = round(
		max(part.reorder_qty + max(-levels.projected, 0.0), part.order_point - levels.projected),
		FLOAT_PRECISION,
	)
	if quantity <= 0:
		return 0.0
	quantity = round(max(quantity, part.min_qty), FLOAT_PRECISION)
	return float(ceil(quantity)) if part.must_be_whole else quantity


def quantity_in_uom(quantity: float, conversion_factor: float | None, must_be_whole: bool) -> float:
	"""A quantity in the stock UOM, as a Purchase Order row of another UOM counts it, as the ERP's own reorder does."""
	converted = quantity / (conversion_factor or 1.0)
	return (
		float(ceil(round(converted, FLOAT_PRECISION))) if must_be_whole else round(converted, FLOAT_PRECISION)
	)
