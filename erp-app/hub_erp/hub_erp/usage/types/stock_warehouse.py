# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class StockWarehouse:
	"""The warehouse that purchasing counts stock in, with every warehouse under it.

	`lft` and `rgt` are its place in the Warehouse tree: a warehouse is inside it when its own `lft` and
	`rgt` fall between them.
	"""

	name: str
	company: str
	lft: int
	rgt: int
