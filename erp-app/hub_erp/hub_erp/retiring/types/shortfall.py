# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Shortfall:
	"""A retiring part that a Sales Order takes more of from a warehouse than is available there."""

	item_code: str
	warehouse: str
	# What all the order's lines for the part take from the warehouse.
	ordered: float
	# The Bin's `actual_qty` - `reserved_qty`, and 0 when that is below 0.
	available: float
	# The rows of the order that take it.
	rows: tuple[int, ...]
	# True when some of those rows are Product Bundles that pack the part.
	in_bundle: bool = False
