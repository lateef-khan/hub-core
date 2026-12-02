# License: MIT
"""Issue Summary by Issue Type: for each issue type, how many cases it has, and how many of them are in each status.

Hub Core's version of the ERP's Issue Summary with "Based On: Issue Type", which reads the one `issue_type` field that is
hidden now (`service/case_issue_types.py`). A case counts once under each type it has, so the rows add up to more than the
number of cases when a case has two types. The cases with no type are in the "Not set" row."""

import frappe
from frappe import _

from hub_erp.service.case_issue_types import cases_with_types, label_of, types_of_cases

# The statuses of an Issue (the ERP's `status` Select), with the column each one gets.
STATUSES = {
	"Open": "open",
	"Replied": "replied",
	"On Hold": "on_hold",
	"Resolved": "resolved",
	"Closed": "closed",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})

	return columns(), rows(cases_with_types(filters))


def rows(cases: list[dict]) -> list[dict]:
	return [
		{
			"issue_type": label_of(issue_type),
			"total_issues": len(of_type),
			**{
				column: sum(case["status"] == status for case in of_type)
				for status, column in STATUSES.items()
			},
		}
		for issue_type, of_type in types_of_cases(cases).items()
	]


def columns() -> list[dict]:
	return [
		{"fieldname": "issue_type", "label": _("Issue Type"), "fieldtype": "Data", "width": 220},
		{"fieldname": "total_issues", "label": _("Total Issues"), "fieldtype": "Int", "width": 110},
		*(
			{"fieldname": column, "label": _(status), "fieldtype": "Int", "width": 100}
			for status, column in STATUSES.items()
		),
	]
