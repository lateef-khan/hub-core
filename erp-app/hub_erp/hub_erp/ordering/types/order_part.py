# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class OrderPart:
	"""A part of a Supplier Group's suppliers, with what the order rule needs to know about it."""

	item_code: str
	supplier: str
	# The shelf the Material Request line is for: the warehouse of the item's Item Reorder row.
	warehouse: str
	# The row's `warehouse_reorder_level`: the stock at which the part is ordered.
	order_point: float
	# The row's `warehouse_reorder_qty`: how much to order (typed, or `cover_months` of usage).
	reorder_qty: float
	# The least the supplier sells: the larger of the Item Supplier row's and the Item's `min_order_qty`.
	min_qty: float
	# The part's stock UOM cannot be split.
	must_be_whole: bool
