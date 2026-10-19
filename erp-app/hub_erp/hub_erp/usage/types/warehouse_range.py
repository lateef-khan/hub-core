# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class WarehouseRange:
	"""A warehouse and every warehouse under it, as the `lft` and `rgt` of its place in the Warehouse tree."""

	lft: int
	rgt: int
