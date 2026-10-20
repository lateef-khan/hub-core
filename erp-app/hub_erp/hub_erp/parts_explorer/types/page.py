# License: MIT

from dataclasses import dataclass, field
from typing import Any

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
	# A row with rows below it opens only to its alternatives (`Row.alternatives_only`).
	expanded: bool = False
	# In a compare: the fields of the BOM itself that differ, `(fieldname, older, newer)`.
	header: list[tuple[str, Any, Any]] = field(default_factory=list)
	# In a compare: how many lines of each kind pass the filters in all pages, `added`, `removed`, `changed` and
	# `unchanged` (counted also when they are not shown).
	changes: dict[str, int] = field(default_factory=dict)
