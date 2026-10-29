# License: MIT
"""The coverage rule: the end dates an Item gives, what a unit's coverage says on a day, and what its Serial
No keeps as a copy.

Plain functions with no Frappe in them, so the coverage code (`coverage.py`) and the tests use the same rule.
A coverage row is any object with `name`, `start_date`, `parts_end_date`, `labor_end_date` and `customer`.
"""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.service.types.periods import Periods
from hub_erp.service.types.stamp import Stamp

# The Item fields `periods_of` reads.
ITEM_FIELDS = [
	"warranty_period",
	"warranty_labor_period",
	"is_warranty_plan",
	"plan_parts_period",
	"plan_labor_period",
]
# The Item fields `is_registrable` reads.
REGISTRABLE_FIELDS = [*ITEM_FIELDS, "disabled", "has_variants", "has_serial_no"]
ACTIVE = "Active"
EXPIRED = "Expired"
VOID = "Void"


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
	"""Whether a customer can register a unit of this Item: it gives a warranty (it has coverage periods) or tracks
	serials (Has Serial No), and it is enabled, not a template and not a warranty plan."""
	if item.get("disabled") or item.get("has_variants") or item.get("is_warranty_plan"):
		return False
	return bool(item.get("has_serial_no")) or periods_of(item).any


def end_date(start: date, days: int | None) -> date | None:
	"""The last day of `days` days of coverage from `start`. None when there are no days."""
	return start + timedelta(days=days) if days else None


def latest(dates: Iterable[date | None]) -> date | None:
	"""The latest of the dates that are set. Never a sum: two coverages of one unit do not add up."""
	return max((d for d in dates if d), default=None)


def status_of(parts_end_date: date | None, labor_end_date: date | None, today: date) -> str:
	"""Active until the later end date has passed, then Expired."""
	end = latest((parts_end_date, labor_end_date))
	return EXPIRED if end and end < today else ACTIVE


def answer(rows: Iterable, on_date: date) -> CoverageAnswer:
	"""What the submitted coverage of one unit says on `on_date`.

	Only a coverage that has started counts. The unit is covered until the latest end date of them all.
	"""
	started = [row for row in rows if row.start_date <= on_date]
	parts_until = latest(row.parts_end_date for row in started)
	labor_until = latest(row.labor_end_date for row in started)
	return CoverageAnswer(
		parts_covered_until=parts_until,
		labor_covered_until=labor_until,
		parts_covered=parts_until is not None and on_date <= parts_until,
		labor_covered=labor_until is not None and on_date <= labor_until,
		coverages=tuple(
			row.name
			for row in started
			if any(end is not None and on_date <= end for end in (row.parts_end_date, row.labor_end_date))
		),
	)


def stamp(rows: Iterable) -> Stamp:
	"""The Serial No's copy of its submitted coverage: the latest end date of all of them, and the customer of
	the one that started last. `rows` are in the order they were made, so a tie goes to the newest."""
	rows = list(rows)
	newest = sorted(
		(row for row in rows if row.customer),
		key=lambda row: row.start_date,
	)
	return Stamp(
		warranty_expiry_date=latest(end for row in rows for end in (row.parts_end_date, row.labor_end_date)),
		customer=newest[-1].customer if newest else None,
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
