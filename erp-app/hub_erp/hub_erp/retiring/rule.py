# License: MIT
"""The rules for a retiring part: an Item with ERPNext's Allow Purchase (`is_purchase_item`) off and Allow Sales on.

ERPNext lets a retiring part be sold and refuses to buy it, but it does not stop the reorder rules from
picking it, and it sells it past its stock. These functions hold what Hub Core adds: which parts the order
and usage jobs leave alone, and which Sales Order lines take more than the stock that is free.
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime

from hub_erp.retiring.types.order_line import OrderLine
from hub_erp.retiring.types.shortfall import Shortfall

QUANTITY_PRECISION = 6


def is_past_end_of_life(end_of_life: date | str | None, today: date) -> bool:
	"""ERPNext's own test (`validate_end_of_life`): the End of Life is set, and is today or earlier."""
	if not end_of_life or end_of_life == "0000-00-00":
		return False
	if isinstance(end_of_life, datetime):
		day = end_of_life.date()
	elif isinstance(end_of_life, date):
		day = end_of_life
	else:
		day = date.fromisoformat(str(end_of_life)[:10])
	return day <= today


def is_orderable(is_purchase_item, end_of_life: date | str | None, today: date) -> bool:
	"""Whether the jobs may buy the part: Allow Purchase is on, and it is not past its End of Life."""
	return bool(is_purchase_item) and not is_past_end_of_life(end_of_life, today)


def shortfalls(lines: Iterable[OrderLine], available: Mapping[tuple[str, str], float]) -> list[Shortfall]:
	"""The (part, warehouse) pairs the lines take more from than `available` holds, in order of first row.

	`available` maps (item code, warehouse) to the free stock; a pair it lacks has none. The lines of one
	part in one warehouse are added up, since together they take the stock. So are the parts a Product Bundle
	line packs, and the part's own lines."""
	taken: dict[tuple[str, str], tuple[float, list[int], bool]] = {}
	for line in lines:
		quantity, rows, in_bundle = taken.setdefault((line.item_code, line.warehouse), (0.0, [], False))
		taken[(line.item_code, line.warehouse)] = (
			quantity + line.quantity,
			[*rows, line.row],
			in_bundle or line.bundled,
		)
	short = []
	for (item_code, warehouse), (quantity, rows, in_bundle) in taken.items():
		free = max(available.get((item_code, warehouse), 0.0), 0.0)
		if round(quantity, QUANTITY_PRECISION) > round(free, QUANTITY_PRECISION):
			short.append(Shortfall(item_code, warehouse, quantity, free, tuple(rows), in_bundle))
	return short
