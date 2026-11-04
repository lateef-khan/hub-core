# License: MIT

from dataclasses import dataclass, field
from datetime import date

from hub_erp.item_explorer.prices import PriceColumn
from hub_erp.item_explorer.types.filters import Filters
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.usage.types.stock_warehouse import StockWarehouse


@dataclass
class Scope:
	"""What one call of the row builder works with: the filters, and what they mean on this site."""

	filters: Filters
	# The names of the chosen Item Group and every group under it. None: no Item Group chosen.
	groups: frozenset[str] | None
	# Where stock is counted. None: every warehouse.
	warehouse: StockWarehouse | None
	today: date
	# The money columns this user may read (`prices.readable_columns`).
	price_columns: list[PriceColumn]
	# The BOM Item fields in the list view (`columns.line_fields`), whose values a line row carries.
	line_fields: list[str]
	# The Items read so far, by code.
	items: dict[str, ItemInfo] = field(default_factory=dict)
	# The Items read so far that pass the page's Filter button (`Filters.item_filters`).
	passing: set[str] = field(default_factory=set)
