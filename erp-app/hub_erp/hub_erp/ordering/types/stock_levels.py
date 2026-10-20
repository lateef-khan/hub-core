# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class StockLevels:
	"""What one item has in the stock warehouse and the warehouses under it, added up."""

	# The Bin quantities.
	actual: float = 0.0
	reserved: float = 0.0
	ordered: float = 0.0
	indented: float = 0.0
	# The quantity on draft Purchase Orders that no Material Request line is behind. A draft line that
	# came from a Material Request is already in `indented`, so it is not counted twice.
	on_draft_orders: float = 0.0

	@property
	def available(self) -> float:
		"""What is in the stock warehouse and not promised to a customer."""
		return self.actual - self.reserved

	@property
	def in_transit(self) -> float:
		"""What is on the way: ordered, requested, or on a draft Purchase Order."""
		return self.ordered + self.indented + self.on_draft_orders

	@property
	def projected(self) -> float:
		return self.available + self.in_transit
