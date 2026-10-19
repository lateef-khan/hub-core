# License: MIT

from dataclasses import dataclass

from hub_erp.ordering.types.order_part import OrderPart


@dataclass(frozen=True)
class OrderLine:
	"""A part that is due, and how much of it to order."""

	part: OrderPart
	quantity: float
	# `available + in_transit` as the rule saw it: shown on the Material Request line as projected on hand.
	projected: float
