# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ReserveLine:
	"""A stock line of a Sales Order that "Reserve stock" looks at: the stock it still needs in its warehouse.

	`reservable` is False when ERPNext will not reserve the line: its Reserve Stock box is off, or its warehouse is a
	group.
	"""

	item_code: str
	warehouse: str
	unreserved_qty: float
	reservable: bool
	# The Sales Order Item.
	name: str
