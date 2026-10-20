# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Stamp:
	"""What a Serial No keeps as a copy of its coverage."""

	warranty_expiry_date: date | None
	# The customer of the newest coverage. None: no coverage names one, so the Serial No keeps its own.
	customer: str | None
