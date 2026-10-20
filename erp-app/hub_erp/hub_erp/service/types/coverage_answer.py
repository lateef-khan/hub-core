# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CoverageAnswer:
	"""What the coverage of one unit says on one day (`coverage.resolve`)."""

	# The latest parts and labor end dates of the coverage that has started. None: none has one.
	parts_covered_until: date | None
	labor_covered_until: date | None
	parts_covered: bool
	labor_covered: bool
	# The Warranty Coverages that still cover the unit on that day, by name.
	coverages: tuple[str, ...]
