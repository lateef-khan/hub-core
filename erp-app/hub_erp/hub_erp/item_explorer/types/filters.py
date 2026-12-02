# License: MIT

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Filters:
	"""What the Item Explorer's filter bar says. A blank value is a filter left off."""

	bom: str = ""
	item_group: str = ""
	warehouse: str = ""
	# What the page's Filter button says about the Item, in the framework's own filter format: a list of
	# `[doctype, fieldname, operator, value]` (see `shop/catalog_filters.parse`). It applies to the Item of every row.
	item_filters: list[list] = field(default_factory=list)
	# A second BOM to compare the chosen one with: the grid then shows what changed from it to `bom`. Needs `bom`.
	compare_with: str = ""
	# What the user typed under a column's heading, by column: Item, Item Name, and the text fields of BOM Item that
	# have a column. A line shows when its value has the text in it, whatever the case. Blank ones are left out.
	columns: dict[str, str] = field(default_factory=dict)
