# License: MIT

from datetime import date
from unittest import mock

from hub_erp.hub_erp.report.issue_analytics_by_issue_type import issue_analytics_by_issue_type as analytics
from hub_erp.hub_erp.report.issue_summary_by_issue_type import issue_summary_by_issue_type as summary


class Row(dict):
	__getattr__ = dict.get


def case(name, status, opened, *types):
	return Row(name=name, status=status, opening_date=opened, types=list(types))


# Three cases. ISS-1 has two types, so it counts under both.
CASES = [
	case("ISS-1", "Open", date(2026, 1, 5), "Refund", "Setup"),
	case("ISS-2", "Closed", date(2026, 2, 6), "Refund"),
	case("ISS-3", "Open", date(2026, 2, 7)),
]
FILTERS = {"from_date": "2026-01-01", "to_date": "2026-03-31"}


def run(report, filters=None):
	with (
		mock.patch.object(report, "frappe") as frappe,
		mock.patch.object(report, "_", side_effect=lambda text: text),
		mock.patch.object(report, "getdate", date.fromisoformat, create=True),
		mock.patch("hub_erp.service.case_issue_types._", side_effect=lambda text: text),
		mock.patch.object(report, "cases_with_types", return_value=CASES),
	):
		frappe._dict = Row
		return report.execute({**FILTERS, **(filters or {})})


def test_the_summary_counts_a_case_with_two_types_under_both_of_them():
	columns, rows = run(summary)

	assert [column["fieldname"] for column in columns] == [
		"issue_type",
		"total_issues",
		"open",
		"replied",
		"on_hold",
		"resolved",
		"closed",
	]
	assert rows == [
		{
			"issue_type": "Refund",
			"total_issues": 2,
			"open": 1,
			"replied": 0,
			"on_hold": 0,
			"resolved": 0,
			"closed": 1,
		},
		{
			"issue_type": "Setup",
			"total_issues": 1,
			"open": 1,
			"replied": 0,
			"on_hold": 0,
			"resolved": 0,
			"closed": 0,
		},
		{
			"issue_type": "Not set",
			"total_issues": 1,
			"open": 1,
			"replied": 0,
			"on_hold": 0,
			"resolved": 0,
			"closed": 0,
		},
	]


def test_the_analytics_counts_a_case_with_two_types_under_both_in_the_month_it_was_opened():
	columns, rows = run(analytics)

	assert [column["fieldname"] for column in columns] == [
		"issue_type",
		"2026-01",
		"2026-02",
		"2026-03",
		"total",
	]
	assert rows == [
		{"issue_type": "Refund", "2026-01": 1, "2026-02": 1, "2026-03": 0, "total": 2},
		{"issue_type": "Setup", "2026-01": 1, "2026-02": 0, "2026-03": 0, "total": 1},
		{"issue_type": "Not set", "2026-01": 0, "2026-02": 1, "2026-03": 0, "total": 1},
	]


def test_the_analytics_names_the_periods_of_each_range_in_time_order():
	first, last = date(2025, 12, 29), date(2026, 4, 2)

	assert analytics.periods_between(first, last, "Quarterly") == ["2025-Q4", "2026-Q1", "2026-Q2"]
	assert analytics.periods_between(first, last, "Yearly") == ["2025", "2026"]
	# 2025-12-29 is in ISO week 1 of 2026.
	assert analytics.periods_between(first, date(2026, 1, 12), "Weekly") == [
		"2026-W01",
		"2026-W02",
		"2026-W03",
	]
