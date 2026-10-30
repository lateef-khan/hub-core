# License: MIT
"""Whether "Reserve stock" can fill a whole order from the stock that is free to reserve now."""

from collections.abc import Iterable, Mapping

from hub_erp.shipping.stage import TOLERANCE
from hub_erp.shipping.types.reserve_line import ReserveLine


def stock_needed(lines: Iterable[ReserveLine]) -> dict[tuple[str, str], float] | None:
	"""The stock the order still needs per (item, warehouse), or None when ERPNext cannot reserve a line it needs."""
	needed: dict[tuple[str, str], float] = {}
	for line in lines:
		if line.unreserved_qty <= TOLERANCE:
			continue
		if not line.reservable:
			return None
		key = (line.item_code, line.warehouse)
		needed[key] = needed.get(key, 0) + line.unreserved_qty
	return needed


def can_fill(
	needed: Mapping[tuple[str, str], float] | None, available: Mapping[tuple[str, str], float]
) -> bool:
	"""True when the free stock covers everything the order needs."""
	if needed is None:
		return False
	return all(available.get(key, 0) >= qty - TOLERANCE for key, qty in needed.items())
