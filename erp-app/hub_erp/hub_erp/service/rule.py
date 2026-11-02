# License: MIT
"""The coverage rule: the end dates an Item gives, what a unit's coverage says on a day, and what its Serial
No keeps as a copy.

Plain functions with no Frappe in them, so the coverage code (`coverage.py`) and the tests use the same rule.
A coverage row is any object with `name`, `start_date`, `customer` and `components`: its Components rows, each with
`component`, `end_date` and `lifetime`.

A warranty has components (parts, labor, a frame, a motor...). An Item's terms (its Warranty Terms table, each row a
component, a use or none, and days or lifetime) give each component its end. An Item with no terms gives the default
Parts and Labor components its two old periods. What a coverage says of parts and of labor is what its rows of the
default Parts and Labor components say.
"""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.component_end import ComponentEnd
from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.service.types.coverage_view import CoverageView
from hub_erp.service.types.default_components import DefaultComponents
from hub_erp.service.types.periods import Periods
from hub_erp.service.types.stamp import Stamp
from hub_erp.service.types.term import Term

# The Item fields `periods_of` reads.
ITEM_FIELDS = [
	"warranty_period",
	"warranty_labor_period",
	"is_warranty_plan",
	"plan_parts_period",
	"plan_labor_period",
]
# The Item fields `is_registrable` reads, with `has_warranty_terms`: whether the Item has a term that gives something.
REGISTRABLE_FIELDS = [*ITEM_FIELDS, "disabled", "has_variants", "has_serial_no"]
# The Item Warranty Term fields `terms_of` reads.
TERM_FIELDS = ["component", "use", "days", "lifetime"]
NO_DEFAULTS = DefaultComponents(parts=None, labor=None)
# How far after its start a lifetime component ends in the Serial No copy (`stamp`).
LIFETIME_YEARS = 100
ACTIVE = "Active"
EXPIRED = "Expired"
VOID = "Void"
# The status of a coverage view (`view_of`).
COVERED = "covered"
PARTLY = "partly"
NOT_COVERED = "none"


def periods_of(item: Mapping[str, Any]) -> Periods:
	"""The days of parts and labor coverage an Item gives.

	A plan Item (`is_warranty_plan`) gives `plan_parts_period` and `plan_labor_period`. Any other Item gives
	ERPNext's `warranty_period` and our `warranty_labor_period`. A blank labor period is the parts period;
	a 0 is no labor coverage. Each period is a total from the start date.
	"""
	if item.get("is_warranty_plan"):
		parts, labor = item.get("plan_parts_period"), item.get("plan_labor_period")
	else:
		parts, labor = item.get("warranty_period"), item.get("warranty_labor_period")
	parts_days = _days(parts)
	labor_days = parts_days if _is_blank(labor) else _days(labor)
	return Periods(parts_days=parts_days or None, labor_days=labor_days or None)


def is_registrable(item: Mapping[str, Any]) -> bool:
	"""Whether a customer can register a unit of this Item: it gives a warranty (it has warranty terms, read as
	`has_warranty_terms`, or coverage periods) or tracks serials (Has Serial No), and it is enabled, not a template and
	not a warranty plan."""
	if item.get("disabled") or item.get("has_variants") or item.get("is_warranty_plan"):
		return False
	return bool(item.get("has_serial_no") or item.get("has_warranty_terms")) or periods_of(item).any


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
	defaults: DefaultComponents,
) -> list[Term]:
	"""What an Item's warranty gives each component, for `use`.

	An Item with term rows: the rows of `use` (with no use given, the first use the table names), and the rows with no
	use for a component `use` has no row of its own. A row of `use` with no days and no lifetime takes that component out.
	An Item with no term rows: its periods (`periods_of`), as the default Parts and Labor components.
	"""
	rows = list(term_rows)
	if not rows:
		periods = periods_of(item)
		implied = ((defaults.parts, periods.parts_days), (defaults.labor, periods.labor_days))
		return [Term(component=name, days=days) for name, days in implied if name and days]
	use = use or next(iter(uses_of(rows)), None)
	own = {row.get("component") for row in rows if use and row.get("use") == use}
	terms, seen = [], set()
	for row in rows:
		component = row.get("component")
		mine = row.get("use") == use if row.get("use") else component not in own
		if not component or not mine or component in seen:
			continue
		seen.add(component)
		days, lifetime = _days(row.get("days")), bool(row.get("lifetime"))
		if lifetime or days:
			terms.append(Term(component=component, days=None if lifetime else days, lifetime=lifetime))
	return terms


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


def answer(rows: Iterable, on_date: date, defaults: DefaultComponents = NO_DEFAULTS) -> CoverageAnswer:
	"""What the submitted coverage of one unit says on `on_date`.

	Only a coverage that has started counts. Each component is covered until its latest end date of them all, or for
	life when one coverage covers it for life. `defaults` names the components the parts and labor answers are about.
	"""
	started = [row for row in rows if row.start_date <= on_date]
	merged = _merge(started)
	parts_until, parts_lifetime = merged.get(defaults.parts, (None, False))
	labor_until, labor_lifetime = merged.get(defaults.labor, (None, False))
	named = tuple(
		ComponentAnswer(
			component=name,
			covered_until=None if lifetime else until,
			covered=lifetime or (until is not None and on_date <= until),
			lifetime=lifetime,
		)
		for name, (until, lifetime) in sorted(
			merged.items(), key=lambda item: (item[0] != defaults.parts, item[0] != defaults.labor)
		)
	)
	return CoverageAnswer(
		parts_covered_until=parts_until,
		labor_covered_until=labor_until,
		parts_covered=parts_lifetime or (parts_until is not None and on_date <= parts_until),
		labor_covered=labor_lifetime or (labor_until is not None and on_date <= labor_until),
		coverages=tuple(row.name for row in started if _covers(row, on_date)),
		parts_lifetime=parts_lifetime,
		labor_lifetime=labor_lifetime,
		components=tuple(row for row in named if row.component not in (defaults.parts, defaults.labor)),
		named=named,
	)


def view_of(answer: CoverageAnswer) -> CoverageView:
	"""What the coverage screens show of an answer: covered when every component it names is, partly when some are,
	else not covered; and its components, the covered ones first."""
	rows = answer.named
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


def stamp(rows: Iterable, defaults: DefaultComponents) -> Stamp:
	"""The Serial No's copy of its submitted coverage: the latest end date of their default Parts and Labor components,
	and the customer of the one that started last. `rows` are in the order they were made, so a tie goes to the
	newest.

	ERPNext reads an empty date as no warranty, so a default component covered for life is copied as its row's start
	date plus `LIFETIME_YEARS` years. The coverage rows keep the real lifetime."""
	rows = list(rows)
	newest = sorted(
		(row for row in rows if row.customer),
		key=lambda row: row.start_date,
	)
	return Stamp(
		warranty_expiry_date=latest(
			_far_future(row.start_date) if part.lifetime else part.end_date
			for row in rows
			for part in _components(row)
			if part.component in (defaults.parts, defaults.labor)
		),
		customer=newest[-1].customer if newest else None,
	)


def _far_future(start: date) -> date:
	"""`start` plus `LIFETIME_YEARS` years. 29 February in a year with no 29 February becomes the 28th."""
	year = start.year + LIFETIME_YEARS

	try:
		return start.replace(year=year)
	except ValueError:
		return start.replace(year=year, day=28)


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
