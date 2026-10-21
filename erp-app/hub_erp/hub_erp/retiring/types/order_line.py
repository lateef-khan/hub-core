# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class OrderLine:
	"""One Sales Order line, or one part of a Product Bundle line, with the stock it takes from its warehouse."""

	row: int
	item_code: str
	warehouse: str
	# The quantity in the Item's stock UOM.
	quantity: float
	# True for a part packed in a Product Bundle line; `row` is then the bundle line's row.
	bundled: bool = False
