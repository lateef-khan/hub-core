# License: MIT

from dataclasses import dataclass

from hub_erp.parts_explorer.types.row import Row


@dataclass(frozen=True)
class Page:
	"""One page of the grid's top rows."""

	rows: list[Row]
	# How many top rows the filters match, in all pages.
	total: int
	# The `start` of the next page, or None on the last page.
	next_start: int | None
	# True when each top row is followed by its matching rows below (a BOM chosen with Item Group, Search or a filter of
	# another app). Such a page is counted in top rows: `total` and `next_start` do not count the rows under them.
	expanded: bool = False
