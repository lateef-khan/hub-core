# License: MIT
"""Checks of "Solved remotely" on a real ERP site: the Resolution Types a site starts with, the Issue that closes with the
text and the type, and the cases it refuses.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_solve_remotely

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

from hub_erp.service import claims, resolution_types, solve_remotely
from hub_erp.service.__tests__.test_live_claims import UNIT, as_user, cover, make_issue, make_masters
from hub_erp.service.apply import apply_service_fields, seed_service

REP = "sr-rep@example.com"
OUTSIDER = "sr-outsider@example.com"
RESET = "Reset or setting"


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "SR",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()


class TestSolveRemotelyLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=365)
		make_user(REP, ["Support Team"])
		make_user(OUTSIDER, ["Stock User"])

	def test_the_field_the_doctype_and_the_starting_types_are_made_and_a_second_run_changes_nothing(self):
		assert frappe.get_meta("Issue").has_field("resolution_type")
		assert frappe.db.exists("DocType", "Resolution Type")
		for name in resolution_types.STARTING_TYPES:
			assert frappe.db.exists("Resolution Type", name), name
		apply_service_fields()
		assert seed_service() == []

	def test_the_case_is_closed_with_what_solved_it_and_how(self):
		issue = make_issue(serial_no=UNIT).insert()
		result = solve_remotely.solve(issue.name, "Reset the console; the belt runs.", RESET)
		assert result == {"issue": issue.name, "status": "Closed"}
		issue.reload()
		assert issue.status == "Closed"
		assert issue.resolution_type == RESET
		assert "Reset the console; the belt runs." in issue.resolution_details

	def test_a_resolution_type_is_not_required_and_the_text_is_kept_as_text(self):
		issue = make_issue(serial_no=UNIT).insert()
		solve_remotely.solve(issue.name, "<b>Walked</b> them through it.")
		issue.reload()
		assert issue.resolution_type is None
		assert "<b>" not in issue.resolution_details
		assert "Walked" in issue.resolution_details

	def test_a_support_agent_may_solve_a_case_and_read_the_types(self):
		issue = make_issue(serial_no=UNIT).insert()
		with as_user(REP):
			assert frappe.has_permission("Resolution Type", "read")
			solve_remotely.solve(issue.name, "Reset it.", RESET)
		assert frappe.db.get_value("Issue", issue.name, "status") == "Closed"

	def test_a_person_who_may_not_write_issues_is_refused(self):
		issue = make_issue(serial_no=UNIT).insert()
		with as_user(OUTSIDER), self.assertRaises(frappe.PermissionError):
			solve_remotely.solve(issue.name, "Reset it.")
		assert frappe.db.get_value("Issue", issue.name, "status") == "Open"

	def test_nothing_written_is_refused(self):
		issue = make_issue(serial_no=UNIT).insert()
		with self.assertRaises(frappe.ValidationError):
			solve_remotely.solve(issue.name, "   ")

	def test_a_case_that_is_over_is_not_solved_again(self):
		issue = make_issue(serial_no=UNIT).insert()
		solve_remotely.solve(issue.name, "Done.")
		with self.assertRaises(frappe.ValidationError):
			solve_remotely.solve(issue.name, "Done again.")

	def test_a_case_with_an_open_claim_is_refused_until_the_claim_is_over(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		with self.assertRaises(frappe.ValidationError):
			solve_remotely.solve(issue.name, "Done.")
		frappe.db.set_value("Warranty Claim", claim.name, "status", "Cancelled")
		solve_remotely.solve(issue.name, "Done.")
		assert frappe.db.get_value("Issue", issue.name, "status") == "Closed"

	def test_a_missing_or_disabled_type_is_refused(self):
		issue = make_issue(serial_no=UNIT).insert()
		with self.assertRaises(frappe.ValidationError):
			solve_remotely.solve(issue.name, "Done.", "No Such Type")
		frappe.db.set_value("Resolution Type", RESET, "disabled", 1)
		self.addCleanup(frappe.db.set_value, "Resolution Type", RESET, "disabled", 0)
		with self.assertRaises(frappe.ValidationError):
			solve_remotely.solve(issue.name, "Done.", RESET)
		assert frappe.db.get_value("Issue", issue.name, "status") == "Open"
