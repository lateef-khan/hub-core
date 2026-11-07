# License: MIT
"""The floor rule: whether a line's rate is below the floors the Pricing Rules give it.

Plain functions with no Frappe in them, so the check (`check.py`) and the tests use the same rule. The caller rounds
the rate and every floor price to the field's precision first, as ERPNext rounds a rate.
"""

from hub_erp.price_floor.types.floor import Floor


def breach(rate: float, floors: list[Floor]) -> Floor | None:
	"""The floor the line's `rate` is below, or None when it is at or above every one. A blocking floor is named
	before a warning one, and of two of a kind the higher."""
	below = [floor for floor in floors if rate < floor.price]
	return max(below, key=lambda floor: (floor.block, floor.price), default=None)
