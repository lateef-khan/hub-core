# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ItemInfo:
	"""The Item fields the grid shows, or needs to decide a row's Status."""

	name: str
	item_name: str
	item_group: str
	stock_uom: str
	brand: str
	disabled: bool
	end_of_life: date | None
	has_variants: bool
	variant_of: str
	image: str
