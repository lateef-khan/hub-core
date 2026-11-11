# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class QueueTab:
	"""One tab of a fulfillment point's queue: a shared list layout of Sales Order (`layouts.py`)."""

	name: str
	stage: str
	filters: list[list]
	sort_field: str
	sort_order: str
	# Where the tab comes in the list's layout menu.
	layout_order: int
