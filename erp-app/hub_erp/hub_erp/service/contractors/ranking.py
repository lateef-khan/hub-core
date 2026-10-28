# License: MIT
"""Who serves the visit's area, and the order the contractors are listed in.

A contractor serves the area when the visit's postal code starts with one of its postal code prefixes, or the visit's
territory is one of its territories or under one. The list is ranked: those who serve the area first, then those with
every must-have skill of the visit, then those with more of its nice-to-have skills (`skills.py`), then by the estimate
(none last), then by name.

No Frappe here, so the rules can be tested without a site.
"""

import re

SEPARATORS = re.compile(r"[\s,;]+")


def prefixes_of(text: str | None) -> list[str]:
	"""The postal code prefixes typed on a contractor: separated by commas, semicolons, spaces or new lines."""
	return [_postal(part) for part in SEPARATORS.split(text or "") if part.strip()]


def _postal(code: str) -> str:
	"""A postal code compared without its spaces and case: "SW1A 1AA" is "SW1A1AA"."""
	return re.sub(r"\s+", "", code or "").upper()


def postal_match(prefixes: list[str], postal_code: str | None) -> str:
	"""The longest prefix the postal code starts with, or blank."""
	code = _postal(postal_code)
	if not code:
		return ""
	matching = [prefix for prefix in prefixes if prefix and code.startswith(prefix)]
	return max(matching, key=len) if matching else ""


def territory_match(territories: list[str], area: list[str]) -> str:
	"""The contractor's territory nearest to the visit's. `area` is the visit's territory, then each one above it."""
	return next((territory for territory in area if territory in territories), "")


def rank_key(row: dict) -> tuple:
	estimate = row.get("estimate")
	return (
		not row.get("serves_area"),
		not row.get("has_skills"),
		-(row.get("nice_count") or 0),
		estimate is None,
		estimate or 0,
		(row.get("supplier_name") or row.get("supplier") or "").lower(),
	)
