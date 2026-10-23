# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ItemInfo:
	"""The Item fields the grid shows."""

	name: str
	item_name: str
	item_group: str
	stock_uom: str
	brand: str
	disabled: bool
	image: str
