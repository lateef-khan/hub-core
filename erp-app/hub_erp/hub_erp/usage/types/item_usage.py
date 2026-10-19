# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ItemUsage:
	"""The values the usage job writes to one Item."""

	monthly_usage: float
	order_point: float
	usage_from: date | None
