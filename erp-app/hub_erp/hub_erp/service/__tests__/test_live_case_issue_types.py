# License: MIT
"""Checks of a case's several issue types on a real ERP site: two types save and show, a group is refused, the hidden
`issue_type` stays empty, the Issue list filters on a type, and the two reports count a two-type case under both types.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework mocked). On a
bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_case_issue_types

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hub_erp.hub_erp.report.issue_analytics_by_issue_type import issue_analytics_by_issue_type
from hub_erp.hub_erp.report.issue_summary_by_issue_type import issue_summary_by_issue_type
from hub_erp.service.apply import apply_service_fields, seed_service

ROOT = "All Issue Types"
BILLING = "Billing (case types test)"
REFUND = "Refund (case types test)"
SETUP = "Setup (case types test)"


def make_type(name, parent=ROOT, is_group=0):
	return frappe.get_doc(
		{"doctype": "Issue Type", "name": name, "parent_issue_type": parent, "is_group": is_group}
	).insert()


def make_issue(*types, **values):
	return frappe.get_doc(
		{
			"doctype": "Issue",
			"subject": "Case types test",
			"issue_types": [{"issue_type": name} for name in types],
			**values,
		}
	).insert()


class TestCaseIssueTypesLive(IntegrationTestCase):
	def setUp(self):
		apply_service_fields()
		seed_service()
		make_type(BILLING, is_group=1)
		make_type(REFUND, parent=BILLING)
		make_type(SETUP)

	def tearDown(self):
		frappe.db.rollback()

	def test_two_types_on_one_case_save_and_show(self):
		issue = make_issue(REFUND, SETUP)

		assert [row.issue_type for row in frappe.get_doc("Issue", issue.name).issue_types] == [REFUND, SETUP]

	def test_a_group_cannot_be_picked(self):
		with self.assertRaises(frappe.ValidationError):
			make_issue(BILLING)

	def test_the_hidden_field_stays_empty_even_when_a_caller_writes_it(self):
		issue = make_issue(SETUP, issue_type=REFUND)
		issue.reload()

		assert not issue.issue_type
		assert [row.issue_type for row in issue.issue_types] == [SETUP, REFUND]
		assert frappe.get_meta("Issue").get_field("issue_type").hidden

	def test_the_issue_list_filters_on_a_type_of_the_case(self):
		issue = make_issue(REFUND, SETUP)

		for name in (REFUND, SETUP):
			assert issue.name in frappe.get_all(
				"Issue", filters=[["Case Issue Type", "issue_type", "=", name]], pluck="name"
			)

	def test_the_reports_count_a_two_type_case_under_both_types(self):
		make_issue(REFUND, SETUP)
		make_issue(SETUP)
		filters = {"from_date": add_days(today(), -1), "to_date": today()}

		_columns, summary = issue_summary_by_issue_type.execute(filters)
		_columns, analytics = issue_analytics_by_issue_type.execute({**filters, "range": "Yearly"})

		assert {
			row["issue_type"]: row["total_issues"] for row in summary if row["issue_type"] in (REFUND, SETUP)
		} == {
			REFUND: 1,
			SETUP: 2,
		}
		assert {
			row["issue_type"]: row["total"] for row in analytics if row["issue_type"] in (REFUND, SETUP)
		} == {
			REFUND: 1,
			SETUP: 2,
		}
