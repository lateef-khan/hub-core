# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Labor:
	"""The billable time of a claim's visits."""

	hours: float
	amount: float

	@property
	def rate(self) -> float:
		"""The amount of one hour, as one invoice line holds it. 0 when there is no time."""
		return self.amount / self.hours if self.hours else 0.0


@dataclass(frozen=True)
class BillingTotals:
	"""What a claim bills and what it costs."""

	parts_amount: float
	labor_amount: float
	warranty_cost: float

	@property
	def customer_pays(self) -> float:
		return self.parts_amount + self.labor_amount
