# License: MIT
"""The coverage rule: the end dates an Item gives, what a unit's coverage says on a day, and what its Serial No
keeps as a copy.

Plain functions with no framework in them, so the coverage code (`coverage.py`) and the tests use the same rule.
A coverage row is any object with `name`, `start_date`, `customer` and `components`: its Components rows, each with
`component`, `end_date` and `lifetime`.

A warranty has components (a frame, a motor, a battery...), which are the company's data: this code names none of them.
An Item's terms (its Warranty Terms table, each row a component, a use or none, and days or lifetime) give each component
its end. An Item with no terms gives the ERP's own `warranty_period` to the whole unit, a Components row with no
component. Which component covers a spare part is `component_rule.py`.
"""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.component_end import ComponentEnd
from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.service.types.coverage_view import CoverageView
from hub_erp.service.types.stamp import Stamp
from hub_erp.service.types.term import Term

# The Item fields `terms_of` reads.
ITEM_FIELDS = ["warranty_period", "is_warranty_plan"]
# The Item fields `is_registrable` reads, with `has_warranty_terms`: whether the Item has a term that gives something.
REGISTRABLE_FIELDS = [*ITEM_FIELDS, "disabled", "has_variants", "has_serial_no"]
# The Item Warranty Term fields `terms_of` reads.
TERM_FIELDS = ["component", "use", "days", "lifetime"]
# How many days after its start a lifetime component ends in the Serial No copy (`stamp`).
LIFETIME_DAYS = 365000
ACTIVE = "Active"
EXPIRED = "Expired"
VOID = "Void"
# The status of a coverage view (`view_of`).
COVERED = "covered"
PARTLY = "partly"
NOT_COVERED = "none"


def whole_unit_days(item: Mapping[str, Any]) -> int | None:
	"""The days of coverage an Item with no Warranty Terms gives the whole unit: the ERP's `warranty_period`, counted
	from the start date. A plan Item (`is_warranty_plan`) has no period of its own: it gives coverage only through its
	terms. None: no days."""
	if item.get("is_warranty_plan"):
		return None
	return _days(item.get("warranty_period")) or None


def is_registrable(item: Mapping[str, Any]) -> bool:
	"""Whether a customer can register a unit of this Item: it gives a warranty (it has warranty terms, read as
	`has_warranty_terms`, or a Warranty Period) or tracks serials (Has Serial No), and it is enabled, not a template and
	not a warranty plan."""
	if item.get("disabled") or item.get("has_variants") or item.get("is_warranty_plan"):
		return False
	return bool(item.get("has_serial_no") or item.get("has_warranty_terms") or whole_unit_days(item))


def uses_of(term_rows: Iterable[Mapping[str, Any]]) -> list[str]:
	"""The uses an Item's terms name, in the order of its table. A coverage with no use given picks one of them
	(`use_for`)."""
	uses = []
	for row in term_rows:
		use = row.get("use")
		if use and use not in uses:
			uses.append(use)
	return uses


def use_for(
	uses: list[str], use_types: Mapping[str, str], customer_type: str | None, for_dealer: bool = False
) -> str | None:
	"""The use a coverage takes when none is given: the first of `uses` whose Warranty Use is for the buyer's
	`customer_type` (`use_types`, each use's Customer Type), else the first of `uses`. A coverage for a dealer takes the
	first of `uses` too: a dealer is a reseller, not the user, so its Customer Type says nothing about the use."""
	if for_dealer:
		return next(iter(uses), None)
	mine = (use for use in uses if customer_type and use_types.get(use) == customer_type)
	return next(mine, next(iter(uses), None))


def terms_of(
	item: Mapping[str, Any],
	term_rows: Iterable[Mapping[str, Any]],
	use: str | None,
) -> list[Term]:
	"""What an Item's warranty gives each component, for `use`.

	An Item with term rows: the rows of `use` (with no use given, the first use the table names), and the rows with no
	use for a component `use` has no row of its own. A row of `use` with no days and no lifetime takes that component out.
	An Item with no term rows: its `warranty_period` for the whole unit (`whole_unit_days`); a plan Item gives none.
	"""
	rows = list(term_rows)
	if not rows:
		days = whole_unit_days(item)
		return [Term(component=None, days=days)] if days else []
	use = use or next(iter(uses_of(rows)), None)
	own = {row.get("component") for row in rows if use and row.get("use") == use}
	terms, seen = [], set()
	for row in rows:
		component = row.get("component")
		if not _is_for(row, use, own) or component in seen:
			continue

		seen.add(component)
		term = _term_of(component, row)
		if term:
			terms.append(term)

	return terms


def _is_for(row: Mapping[str, Any], use: str | None, own: set) -> bool:
	"""Whether a term row counts for `use`: a row of `use`, or a row with no use for a component `use` has no row of
	its own. A row with no component counts for none."""
	component = row.get("component")
	if not component:
		return False

	return row.get("use") == use if row.get("use") else component not in own


def _term_of(component: str, row: Mapping[str, Any]) -> Term | None:
	"""The term a row gives its component. None for a row with no days and no lifetime: it takes the component out."""
	days, lifetime = _days(row.get("days")), bool(row.get("lifetime"))
	if not (lifetime or days):
		return None

	return Term(component=component, days=None if lifetime else days, lifetime=lifetime)


def ends_of(start: date, terms: Iterable[Term]) -> list[ComponentEnd]:
	"""The end of each term counted from `start`: a coverage's Components rows."""
	return [
		ComponentEnd(
			component=term.component,
			end_date=None if term.lifetime else end_date(start, term.days),
			lifetime=term.lifetime,
		)
		for term in terms
	]


def end_date(start: date, days: int | None) -> date | None:
	"""The last day of `days` days of coverage from `start`. None when there are no days."""
	return start + timedelta(days=days) if days else None


def latest(dates: Iterable[date | None]) -> date | None:
	"""The latest of the dates that are set. Never a sum: two coverages of one unit do not add up."""
	return max((d for d in dates if d), default=None)


def status_of(today: date, components: Iterable) -> str:
	"""Active until the latest end date of the coverage's components has passed, then Expired. A component covered
	for life keeps it Active."""
	components = list(components)
	if any(row.lifetime for row in components):
		return ACTIVE
	end = latest(row.end_date for row in components)
	return EXPIRED if end and end < today else ACTIVE


def answer(rows: Iterable, on_date: date) -> CoverageAnswer:
	"""What the submitted coverage of one unit says on `on_date`.

	Only a coverage that has started counts. Each component is covered until its latest end date of them all, or for
	life when one coverage covers it for life."""
	started = [row for row in rows if row.start_date <= on_date]
	return CoverageAnswer(
		coverages=tuple(row.name for row in started if _covers(row, on_date)),
		components=tuple(
			ComponentAnswer(
				component=name,
				covered_until=None if lifetime else until,
				covered=lifetime or (until is not None and on_date <= until),
				lifetime=lifetime,
			)
			for name, (until, lifetime) in _merge(started).items()
		),
	)


def covers(answer: CoverageAnswer, component: str | None) -> bool:
	"""Whether the coverage covers `component` on the day it was asked for: it names that component and covers it, or it
	covers the whole unit (a row with no component), which covers every component. None: no component, so only the
	whole unit covers it."""
	return any(
		part.covered and (part.component is None or part.component == component) for part in answer.components
	)


def view_of(answer: CoverageAnswer) -> CoverageView:
	"""What the coverage screens show of an answer: covered when every component it names is, partly when some are,
	else not covered; and its components, the covered ones first."""
	rows = answer.components
	covered = sum(row.covered for row in rows)
	if rows and covered == len(rows):
		status = COVERED
	elif covered:
		status = PARTLY
	else:
		status = NOT_COVERED
	return CoverageView(
		status=status,
		covered=covered,
		total=len(rows),
		rows=tuple(sorted(rows, key=lambda row: not row.covered)),
	)


def stamp(rows: Iterable) -> Stamp:
	"""The Serial No's copy of its submitted coverage, from every component of their rows: the latest end
	date, and the customer of the one that started last. `rows` are in the order they were made, so a tie goes to the
	newest.

	The ERP reads an empty date as no warranty, so a row with any component covered for life is copied as its start
	date plus `LIFETIME_DAYS` days, so the unit stays Under Warranty. The coverage rows keep the real lifetime."""
	rows = list(rows)
	newest = sorted(
		(row for row in rows if row.customer),
		key=lambda row: row.start_date,
	)
	return Stamp(
		warranty_expiry_date=latest(
			row.start_date + timedelta(days=LIFETIME_DAYS) if part.lifetime else part.end_date
			for row in rows
			for part in _components(row)
		),
		customer=newest[-1].customer if newest else None,
	)


def _components(row) -> list:
	return list(getattr(row, "components", None) or ())


def _merge(rows: Iterable) -> dict[str, tuple[date | None, bool]]:
	"""Each component the rows name: its latest end date, and whether one row covers it for life."""
	merged: dict[str, tuple[date | None, bool]] = {}
	for row in rows:
		for part in _components(row):
			until, lifetime = merged.get(part.component, (None, False))
			merged[part.component] = (latest((until, part.end_date)), lifetime or bool(part.lifetime))
	return merged


def _covers(row, on_date: date) -> bool:
	return any(
		part.lifetime or (part.end_date is not None and on_date <= part.end_date) for part in _components(row)
	)


def _is_blank(value: Any) -> bool:
	return value is None or str(value).strip() == ""


def _days(value: Any) -> int | None:
	"""A period typed in a Data or Int field, as whole days. Blank or not a number: None."""
	if _is_blank(value):
		return None
	try:
		return max(int(float(str(value).strip())), 0)
	except ValueError:
		return None
