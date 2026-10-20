# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class OrderLine:
	"""One Sales Order line, with the stock it takes from its warehouse."""

	row: int
	item_code: str
	warehouse: str
	# The quantity in the Item's stock UOM.
	quantity: float
