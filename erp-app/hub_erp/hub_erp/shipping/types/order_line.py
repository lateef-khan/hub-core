# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class OrderLine:
	"""A stock line of a Sales Order, in the stock unit: what is still to ship, and how much of that is reserved."""

	pending_qty: float
	reserved_qty: float
