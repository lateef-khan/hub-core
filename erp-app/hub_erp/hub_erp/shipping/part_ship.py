# License: MIT
"""A part ship: a Delivery Note that ships less than it held, and the rest that stays on a draft note. Used by a
partner send's rest (`partner_send.make_backorder`) and by the shipped step (`shipped.py`), so the rule is in one place.

Quantities are in stock units, by order line (`so_detail`). Plain Python: no framework, so it reads the same anywhere."""

from hub_erp.shipping.stage import TOLERANCE


def number(value) -> float:
	return float(value or 0)


def note_lines(note) -> dict[str, float]:
	"""The stock quantity of each order line on the note."""
	lines: dict[str, float] = {}
	for row in note.get("items") or []:
		lines[row.so_detail] = lines.get(row.so_detail, 0) + number(row.stock_qty)

	return lines


def rest_of(held: dict[str, float], shipped: dict[str, float]) -> dict[str, float]:
	"""What a note held and did not ship, by order line."""
	return {
		line: qty - shipped.get(line, 0)
		for line, qty in held.items()
		if qty - shipped.get(line, 0) > TOLERANCE
	}


def cap(rows: list, rest: dict[str, float]) -> list:
	"""The note lines, each lowered so an order line has no more than `rest` of it, in stock units."""
	left = dict(rest)
	kept = []
	for row in rows:
		take = min(number(row.stock_qty), left.get(row.so_detail, 0))
		if take <= TOLERANCE:
			continue

		left[row.so_detail] -= take
		row.stock_qty = take
		row.qty = take / (number(row.conversion_factor) or 1)
		row.idx = len(kept) + 1
		kept.append(row)

	return kept
