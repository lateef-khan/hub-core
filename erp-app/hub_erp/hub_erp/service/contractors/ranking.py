# License: MIT
"""Who serves the visit's area, who the visit's customer or dealer prefers, and the order the contractors are listed in.

A contractor serves the area when the visit's postal code starts with one of its postal code prefixes, or the visit's
territory is one of its territories or under one. The list is ranked by the steps of an assignment rule
(`RankingSteps`), each on or off, in the rule's order (by default this one): the preferred contractors first, by their
priority; then those who serve the area; then those with every must-have skill of the visit, then those with more of its
nice-to-have skills (`skills.py`); then by the estimate (none last). Then by name. A step can also leave a contractor out:
one outside the area, one that lacks a must-have skill, one whose estimate is above a limit.

No Frappe here, so the rules can be tested without a site.
"""

import re
from dataclasses import dataclass

from hub_erp.service.contractors import pricing

SEPARATORS = re.compile(r"[\s,;]+")

# The ranking steps, as an "Offer in Turn" rule's rows name them, in their default order.
PREFERRED = "Preferred"
AREA = "Area"
SKILLS = "Skills"
PRICE = "Price"
STEPS = (PREFERRED, AREA, SKILLS, PRICE)

# Why a step left a contractor out. The explorer shows them translated.
OUTSIDE_AREA = "Outside the area"
LACKS_SKILLS = "Lacks a must-have skill"
ABOVE_PRICE = "Estimate above the limit"


@dataclass(frozen=True)
class RankingSteps:
	"""The ranking steps of an assignment rule, each on or off, with its settings. A step that is off neither orders the
	list nor leaves anyone out."""

	use_preferred: bool = True
	use_area: bool = True
	# Leave out a contractor outside the area, unless the dealer prefers it for this job.
	area_required: bool = False
	# Compare only the first this many characters of the visit's postal code; 0 compares all of it.
	postal_prefix_length: int = 0
	use_skills: bool = True
	must_have_required: bool = False
	use_price: bool = True
	# Leave out a contractor whose estimate is above this; 0 is no limit.
	max_estimate: float = 0.0
	# The order the steps that are on rank in.
	order: tuple[str, ...] = STEPS


# The steps of the Contractor Explorer when no rule applies: every step orders, none leaves anyone out.
DEFAULT_STEPS = RankingSteps()


def prefixes_of(text: str | None) -> list[str]:
	"""The postal code prefixes typed on a contractor: separated by commas, semicolons, spaces or new lines."""
	return [_postal(part) for part in SEPARATORS.split(text or "") if part.strip()]


def _postal(code: str) -> str:
	"""A postal code compared without its spaces and case: "SW1A 1AA" is "SW1A1AA"."""
	return re.sub(r"\s+", "", code or "").upper()


def postal_match(prefixes: list[str], postal_code: str | None, length: int = 0) -> str:
	"""The longest prefix the postal code starts with, or blank. With a `length`, only that many characters of the
	postal code count, so "78704" cut to 3 is "787", which the prefix "7870" does not match."""
	code = _postal(postal_code)
	if length > 0:
		code = code[:length]
	if not code:
		return ""
	matching = [prefix for prefix in prefixes if prefix and code.startswith(prefix)]
	return max(matching, key=len) if matching else ""


def territory_match(territories: list[str], area: list[str]) -> str:
	"""The contractor's territory nearest to the visit's. `area` is the visit's territory, then each one above it."""
	return next((territory for territory in area if territory in territories), "")


def preferred_priority(
	rows: list[dict], contractor: str, postal_code: str | None, area: list[str], length: int = 0
) -> int | None:
	"""The customer's priority for the contractor on this visit (1 is first), or None when the customer does not prefer
	it here. `rows` are the Preferred Contractor rows of the customer `rules.preferred_party` picks; a row with no area
	holds everywhere, a row with postal code prefixes or a territory holds only in that area."""
	found = [
		int(row.get("priority") or 0)
		for row in rows
		if row.get("contractor") == contractor and row_holds(row, postal_code, area, length)
	]
	return min(found) if found else None


def row_holds(row: dict, postal_code: str | None, area: list[str], length: int = 0) -> bool:
	"""Whether a Preferred Contractor row holds for the visit: it has no area, or the visit is in its area."""
	prefixes = prefixes_of(row.get("postal_code_prefixes"))
	territory = row.get("territory") or ""
	if not prefixes and not territory:
		return True
	return bool(
		(prefixes and postal_match(prefixes, postal_code, length))
		or (territory and territory_match([territory], area))
	)


def left_out_reason(row: dict, steps: RankingSteps = DEFAULT_STEPS) -> str:
	"""Why the steps leave the contractor out, or blank when they keep it."""
	preferred = steps.use_preferred and row.get("preferred") is not None
	if steps.use_area and steps.area_required and not row.get("serves_area") and not preferred:
		return OUTSIDE_AREA
	if steps.use_skills and steps.must_have_required and row.get("missing_skills"):
		return LACKS_SKILLS
	estimate = row.get("estimate")
	if steps.use_price and pricing.above_cap(estimate, steps.max_estimate):
		return ABOVE_PRICE
	return ""


def rank_key(row: dict, steps: RankingSteps = DEFAULT_STEPS) -> tuple:
	on = {
		PREFERRED: steps.use_preferred,
		AREA: steps.use_area,
		SKILLS: steps.use_skills,
		PRICE: steps.use_price,
	}
	key: list = []
	for step in steps.order:
		if on.get(step):
			key += _step_key(step, row)

	key.append((row.get("supplier_name") or row.get("supplier") or "").lower())
	return tuple(key)


def _step_key(step: str, row: dict) -> list:
	if step == PREFERRED:
		preferred = row.get("preferred")
		return [preferred is None, preferred or 0]
	if step == AREA:
		return [not row.get("serves_area")]
	if step == SKILLS:
		return [not row.get("has_skills"), -(row.get("nice_count") or 0)]
	estimate = row.get("estimate")
	return [estimate is None, estimate or 0]


def rank(rows: list[dict], steps: RankingSteps = DEFAULT_STEPS) -> tuple[list[dict], list[dict]]:
	"""The rows the steps keep, ranked, and the rows they leave out, ranked too, each with its `left_out` reason."""
	kept, out = [], []
	for row in rows:
		reason = left_out_reason(row, steps)
		(out if reason else kept).append({**row, "left_out": reason})
	return sorted(kept, key=lambda row: rank_key(row, steps)), sorted(
		out, key=lambda row: rank_key(row, steps)
	)
