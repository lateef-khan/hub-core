# License: MIT

from dataclasses import dataclass

from hub_erp.shipping.types.order_line import OrderLine


@dataclass(frozen=True)
class OrderState:
	"""What the ship queue reads from a Sales Order to give it a stage."""

	docstatus: int
	status: str
	per_delivered: float
	# A draft Delivery Note has a line of this order: someone is picking it.
	has_draft_delivery: bool
	lines: tuple[OrderLine, ...]
