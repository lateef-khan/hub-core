# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ComponentAnswer:
	"""What the coverage of one unit says about one component on one day (`CoverageAnswer.components`)."""

	# None: the whole unit.
	component: str | None
	# The latest end date of the coverage that has started. None: it covers for life, or has ended with none.
	covered_until: date | None
	covered: bool
	lifetime: bool
	# The days of coverage left on that day, the last covered day counted: 1 on that day itself. None: for life, or not covered.
	days_left: int | None = None
