# License: MIT
"""Issue Analytics by Issue Type: for each issue type, how many cases were opened in each week, month, quarter or year.

Hub Core's version of ERPNext's Issue Analytics with "Based On: Issue Type", which reads the one `issue_type` field that is
hidden now (`service/case_issue_types.py`). A case counts once under each type it has, so the rows add up to more than the
number of cases when a case has two types. The cases with no type are in the "Not set" row."""

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate

from hub_erp.service.case_issue_types import cases_with_types, label_of, types_of_cases

RANGES = ("Weekly", "Monthly", "Quarterly", "Yearly")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	range_ = filters.range or "Monthly"
	periods = periods_between(getdate(filters.from_date), getdate(filters.to_date), range_)

	return columns(periods), rows(cases_with_types(filters), periods, range_)


def period_of(day: date, range_: str) -> str:
	"""The name of the week, month, quarter or year `day` is in; names sort in time order."""
	match range_:
		case "Weekly":
			iso = day.isocalendar()
			return f"{iso.year}-W{iso.week:02d}"
		case "Quarterly":
			return f"{day.year}-Q{(day.month - 1) // 3 + 1}"
		case "Yearly":
			return f"{day.year}"
		case _:
			return f"{day.year}-{day.month:02d}"


def periods_between(first: date, last: date, range_: str) -> list[str]:
	"""Every period from the one of `first` to the one of `last`, in order, so an empty period is a column of zeros."""
	periods: list[str] = []
	day = first
	while day <= last:
		period = period_of(day, range_)
		if period not in periods:
			periods.append(period)
		day += timedelta(days=1)

	return periods


def rows(cases: list[dict], periods: list[str], range_: str) -> list[dict]:
	rows_ = []
	for issue_type, of_type in types_of_cases(cases).items():
		counts = dict.fromkeys(periods, 0)
		for case in of_type:
			counts[period_of(case["opening_date"], range_)] += 1

		rows_.append({"issue_type": label_of(issue_type), **counts, "total": len(of_type)})

	return rows_


def columns(periods: list[str]) -> list[dict]:
	return [
		{"fieldname": "issue_type", "label": _("Issue Type"), "fieldtype": "Data", "width": 220},
		*({"fieldname": period, "label": period, "fieldtype": "Int", "width": 100} for period in periods),
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Int", "width": 100},
	]
