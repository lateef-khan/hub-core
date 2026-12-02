# License: MIT
"""The join of a drawing's hotspots to the lines of a BOM: plain functions with no framework in them.

A hotspot names a part by the number printed at its callout, and a BOM line names it by the same number in
one of its fields. Many callouts can share a number (a part drawn in several places), and one number can have
more than one BOM line (alternatives, or parts sold together under one callout). The two are matched by `match_key`, so
a BOM that writes `43~01` names the callout the drawing prints as `43-1`.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Any

# What a joined line keeps of a BOM Item row. `stock_qty` and `stock_uom` are the quantity the Item Explorer's Picked
# tray starts a part with.
LINE_FIELDS = ("name", "idx", "item_code", "item_name", "qty", "uom", "stock_qty", "stock_uom", "bom_no")


def callout_key(value: Any) -> str:
	"""The number as text with no spaces around it, so `95`, `" 95 "` and the Int 95 are the same callout."""
	return "" if value is None else str(value).strip()


def match_key(value: Any) -> str:
	"""The number as a hotspot and a BOM line are matched with: `callout_key`, a tilde as a dash, and no leading zero in
	each run of digits, so `43~01`, `43-01` and `43-1` are one callout. Letters stay as they are: 51L and 51R are two
	callouts. Only the match uses it; the BOM and the hotspot keep the number as they write it."""
	return re.sub(r"\d+", lambda digits: digits[0].lstrip("0") or "0", callout_key(value).replace("~", "-"))


def lines_by_callout(lines: Iterable[Mapping[str, Any]], field: str) -> dict[str, list[dict]]:
	"""The BOM lines grouped by the callout number in `field`, each group in the BOM's order. A line with no number
	is in no group."""
	groups: dict[str, list[dict]] = {}
	for line in sorted(lines, key=lambda line: line.get("idx") or 0):
		number = callout_key(line.get(field))
		if number:
			groups.setdefault(number, []).append({key: line.get(key) for key in LINE_FIELDS})
	return groups


def attach(hotspots: Iterable[Mapping[str, Any]], groups: Mapping[str, list[dict]]) -> list[dict]:
	"""Each hotspot with a `lines` list: the lines of `groups` (`lines_by_callout`) under every number that matches the
	hotspot's callout number (`match_key`). A callout with no line has an empty list."""
	matched: dict[str, list[dict]] = {}
	for number, lines in groups.items():
		matched.setdefault(match_key(number), []).extend(lines)
	return [
		{**hotspot, "lines": list(matched.get(match_key(hotspot.get("callout_number")), []))}
		for hotspot in hotspots
	]


def join(hotspots: Iterable[Mapping[str, Any]], lines: Iterable[Mapping[str, Any]], field: str) -> list[dict]:
	"""Each hotspot with a `lines` list: the BOM lines whose `field` is the hotspot's callout number. A callout
	with no line has an empty list. With no `field`, no hotspot has a line."""
	return attach(hotspots, lines_by_callout(lines, field) if field else {})
