# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ItemUsage:
	"""The values the usage job works out for one Item."""

	# What left the stock warehouse per day over the window.
	daily_usage: float
	# The stock level at which the item is ordered again (the Item Reorder row's `warehouse_reorder_level`).
	reorder_level: float
	# How much is ordered (the Item Reorder row's `warehouse_reorder_qty`).
	reorder_qty: float
	usage_from: date | None
