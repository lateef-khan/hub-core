# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Outflow:
	"""The stock of one item that left the stock warehouse in the usage window."""

	quantity: float
	# The day of the first outflow in the window.
	first_date: date
