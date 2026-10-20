# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Periods:
	"""The days of coverage an Item gives. None: no coverage of that kind."""

	parts_days: int | None
	labor_days: int | None

	@property
	def any(self) -> bool:
		return self.parts_days is not None or self.labor_days is not None
