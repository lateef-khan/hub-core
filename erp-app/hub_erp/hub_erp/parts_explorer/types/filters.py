# License: MIT

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Filters:
	"""What the Parts Explorer's filter bar says. A blank value is a filter left off."""

	bom: str = ""
	item_group: str = ""
	warehouse: str = ""
	search: str = ""
	show_disabled: bool = False
	# The values of the filters other apps add (`hub_erp_parts_filters`), by field name. Blank ones are left out.
	extra: dict[str, Any] = field(default_factory=dict)
