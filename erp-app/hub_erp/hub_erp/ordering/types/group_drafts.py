# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class GroupDrafts:
	"""What one run for a Supplier Group made."""

	group: str
	parts_ordered: int
	material_requests: tuple[str, ...]
	# The draft Purchase Orders that got lines, new ones and reused ones.
	purchase_orders: tuple[str, ...]
