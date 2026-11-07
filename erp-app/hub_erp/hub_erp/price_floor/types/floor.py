# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Floor:
	"""The lowest price one Pricing Rule allows for one line (`check.py`)."""

	# The Pricing Rule that gives the floor.
	rule: str
	# The Price List the floor price is read from.
	price_list: str
	# The Item Price on that list, for the line's unit and in the order's currency.
	price: float
	# True: a line below it cannot be saved. False: the person is warned.
	block: bool
