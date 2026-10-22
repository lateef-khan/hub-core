# License: MIT

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Filters:
	"""What the Item Explorer's filter bar says. A blank value is a filter left off."""

	bom: str = ""
	item_group: str = ""
	warehouse: str = ""
	search: str = ""
	show_disabled: bool = False
	# A second BOM to compare the chosen one with: the grid then shows what changed from it to `bom`. Needs `bom`.
	compare_with: str = ""
	# In a compare, also list the lines that did not change.
	show_unchanged: bool = False
	# The values of the filters other apps add (`hub_erp_item_explorer_filters`), by field name. Blank ones are left out.
	extra: dict[str, Any] = field(default_factory=dict)
