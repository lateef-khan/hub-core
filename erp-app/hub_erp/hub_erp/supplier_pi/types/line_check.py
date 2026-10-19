# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class LineCheck:
	"""What the check says about one line of a supplier's PI."""

	# The price list's rate for the item in the PI's currency. None: the price list has no price for it.
	list_rate: float | None
	# (rate - list_rate) / list_rate x 100. None while there is no list rate to compare with.
	change_pct: float | None
	result: str
