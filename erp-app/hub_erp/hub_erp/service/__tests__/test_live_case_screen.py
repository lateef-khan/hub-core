# License: MIT
"""Checks of the case screen on a real ERP site: the customer summary,
the Issue that resolves when its last claim closes, the visit that starts with the customer's address, and the
Conversation field.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_case_screen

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
from frappe.utils import add_days, nowdate

from hub_erp.service import claims, customer_summary, visits
from hub_erp.service.__tests__.test_live_claims import (
	CUSTOMER,
	OTHER_UNIT,
	OUTSIDER,
	PARTS_COMPONENT,
	UNIT,
	WORK_COMPONENT,
	as_user,
	cover,
	make_claim,
	make_issue,
	make_masters,
)
from hub_erp.service.__tests__.test_live_visits import complete, make_task
from hub_erp.service.apply import apply_service_fields, seed_service

ADDRESS = "SC Customer Home"
OTHER_CUSTOMER = "SC Other Customer"
TECHNICIAN = "sc-technician@example.com"


def issue_status(name):
	return frappe.db.get_value("Issue", name, "status")


def make_address():
	if frappe.db.exists("Address", {"address_title": ADDRESS}):
		return frappe.db.get_value("Address", {"address_title": ADDRESS})
	return (
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": ADDRESS,
				"address_type": "Shipping",
				"address_line1": "12 Barton Springs Rd",
				"city": "Austin",
				"country": "United States",
				"links": [{"link_doctype": "Customer", "link_name": CUSTOMER}],
			}
		)
		.insert()
		.name
	)


class TestCaseScreenLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)
		for unit in (UNIT, OTHER_UNIT):
			frappe.db.set_value("Serial No", unit, "customer", CUSTOMER)
		if not frappe.db.exists("Customer", OTHER_CUSTOMER):
			frappe.get_doc({"doctype": "Customer", "customer_name": OTHER_CUSTOMER}).insert()
		if not frappe.db.exists("User", TECHNICIAN):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": TECHNICIAN,
					"first_name": "Technician",
					"send_welcome_email": 0,
					"roles": [{"role": "Projects User"}],
				}
			).insert()

	def test_the_conversation_field_is_made_on_the_issue_and_a_second_run_changes_nothing(self):
		field = frappe.get_meta("Issue").get_field("conversation_url")
		assert (field.fieldtype, field.options) == ("Data", "URL")
		apply_service_fields()
		assert seed_service() == []

	def test_the_conversation_must_be_a_web_address(self):
		issue = make_issue(conversation_url="https://chat.example.com/c/42").insert()
		assert frappe.db.get_value("Issue", issue.name, "conversation_url") == "https://chat.example.com/c/42"
		issue.conversation_url = "not a link"
		with self.assertRaises(frappe.ValidationError):
			issue.save()

	def test_a_javascript_conversation_is_refused(self):
		issue = make_issue()
		issue.conversation_url = "javascript:alert(1)"
		with self.assertRaises(frappe.ValidationError):
			issue.insert()

	def test_the_summary_lists_the_customers_units_with_the_coverage_each_one_has(self):
		summary = customer_summary.get(CUSTOMER)
		by_unit = {unit["serial_no"]: unit for unit in summary["units"]}
		assert list(by_unit) == [UNIT, OTHER_UNIT]
		assert by_unit[UNIT]["components"] == [
			{
				"component": PARTS_COMPONENT,
				"covered": 1,
				"covered_until": str(add_days(nowdate(), 365)),
				"lifetime": 0,
			},
			{
				"component": WORK_COMPONENT,
				"covered": 0,
				"covered_until": str(add_days(nowdate(), -1)),
				"lifetime": 0,
			},
		]
		assert [row["covered"] for row in by_unit[OTHER_UNIT]["components"]] == [1, 1]
		assert by_unit[UNIT]["item_code"] == "SC-TREADMILL"

	def test_the_summary_reads_the_phone_email_and_address_of_the_primary_contact_and_address(self):
		address = make_address()
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Sam",
				"email_ids": [{"email_id": "sam@example.com", "is_primary": 1}],
				"phone_nos": [{"phone": "+1 512 555 0100", "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": CUSTOMER}],
			}
		).insert()
		frappe.db.set_value(
			"Customer",
			CUSTOMER,
			{
				"customer_primary_contact": contact.name,
				"customer_primary_address": address,
				"mobile_no": None,
				"email_id": None,
				"primary_address": None,
			},
		)
		customer = customer_summary.get(CUSTOMER)["customer"]
		# The phone hook stores every number as `+<country code>-<national number>` (`shared/phone.py`).
		assert (customer["phone"], customer["email"], customer["address"]) == (
			"+1-5125550100",
			"sam@example.com",
			"12 Barton Springs Rd, Austin",
		)

	def test_the_summary_does_not_list_the_units_of_other_customers(self):
		assert customer_summary.get(OTHER_CUSTOMER)["units"] == []

	def test_the_summary_has_the_customers_open_cases_claims_and_visits_only(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		visit = make_task(warranty_claim=claim.name, customer=CUSTOMER).insert()
		done_issue = make_issue(subject="Old noise", status="Closed").insert()
		other_issue = make_issue(subject="Not theirs", customer=OTHER_CUSTOMER).insert()
		summary = customer_summary.get(CUSTOMER)
		listed = {row["name"]: row for row in summary["issues"]}
		assert listed[issue.name]["open"] is True
		assert listed[done_issue.name]["open"] is False
		assert other_issue.name not in listed
		assert claim.name in [row["name"] for row in summary["claims"]]
		assert visit.name in [row["name"] for row in summary["visits"]]
		complete(visit)
		after = customer_summary.get(CUSTOMER)
		assert claim.name not in [row["name"] for row in after["claims"]]  # the visit closed it
		assert visit.name not in [row["name"] for row in after["visits"]]

	def test_a_user_gets_only_the_parts_their_roles_may_read(self):
		with as_user(
			OUTSIDER
		):  # Stock User: reads Customer, Serial No and RMA, not Issue, Warranty Claim or Task
			summary = customer_summary.get(CUSTOMER)
		assert [unit["serial_no"] for unit in summary["units"]] == [UNIT, OTHER_UNIT]
		assert (summary["issues"], summary["claims"], summary["visits"]) == ([], [], [])
		assert summary["hidden"] == ["Issue", "Warranty Claim", "Task"]

	def test_a_guest_gets_no_summary(self):
		with as_user("Guest"), self.assertRaises(frappe.PermissionError):
			customer_summary.get(CUSTOMER)

	def test_the_summary_of_a_customer_that_does_not_exist_is_refused(self):
		with self.assertRaises(frappe.DoesNotExistError):
			customer_summary.get("SC Nobody")

	def test_the_visit_that_closes_the_last_claim_resolves_the_issue_and_says_why(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		task = make_task(warranty_claim=claim.name).insert()
		assert issue_status(issue.name) == "Open"
		complete(task, "Partially Completed")
		assert issue_status(issue.name) == "Open"
		complete(task, "Fully Completed")
		assert issue_status(issue.name) == "Resolved"
		comment = frappe.db.get_value(
			"Comment",
			{"reference_doctype": "Issue", "reference_name": issue.name, "comment_type": "Info"},
			"content",
		)
		assert claim.name in comment

	def test_the_issue_stays_open_while_another_of_its_claims_is_open(self):
		issue = make_issue(serial_no=UNIT).insert()
		first = claims.make_warranty_claim(issue.name).insert()
		second = claims.make_warranty_claim(issue.name).insert()
		complete(make_task(warranty_claim=first.name).insert())
		assert issue_status(issue.name) == "Open"
		complete(make_task(warranty_claim=second.name).insert())
		assert issue_status(issue.name) == "Resolved"

	def test_a_cancelled_claim_does_not_keep_the_issue_open(self):
		issue = make_issue(serial_no=UNIT).insert()
		first = claims.make_warranty_claim(issue.name).insert()
		second = claims.make_warranty_claim(issue.name).insert()
		second.status = "Cancelled"
		second.save()
		complete(make_task(warranty_claim=first.name).insert())
		assert issue_status(issue.name) == "Resolved"

	def test_a_person_who_closes_the_claim_in_its_form_resolves_the_issue_too(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		claim.status = "Closed"
		claim.save()
		assert issue_status(issue.name) == "Resolved"

	def test_a_closed_claim_saved_again_does_not_resolve_an_issue_that_was_reopened(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		claim.status = "Closed"
		claim.save()
		frappe.db.set_value("Issue", issue.name, "status", "Open")
		claim.reload()
		claim.resolution_details = "Belt replaced"
		claim.save()
		assert issue_status(issue.name) == "Open"

	def test_a_claim_with_no_issue_closes_without_error(self):
		claim = make_claim(serial_no=UNIT).insert()
		complete(make_task(warranty_claim=claim.name).insert())
		assert frappe.db.get_value("Warranty Claim", claim.name, "status") == "Closed"

	def test_a_technician_who_may_not_edit_issues_still_resolves_the_issue_by_closing_the_visit(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		task = make_task(warranty_claim=claim.name).insert()
		with as_user(TECHNICIAN):
			complete(frappe.get_doc("Task", task.name))
		assert issue_status(issue.name) == "Resolved"

	def test_a_visit_starts_with_the_customers_primary_address_and_territory_when_the_claim_has_none(self):
		address = make_address()
		frappe.db.set_value(
			"Customer", CUSTOMER, {"customer_primary_address": address, "territory": "All Territories"}
		)
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		assert not claim.customer_address
		made = visits.make_task(claim.name)
		assert (made.service_address, made.territory) == (address, "All Territories")

	def test_a_claims_own_address_wins_over_the_customers(self):
		address = make_address()
		frappe.db.set_value("Customer", CUSTOMER, "customer_primary_address", address)
		claim = make_claim(serial_no=UNIT).insert()
		frappe.db.set_value("Warranty Claim", claim.name, "customer_address", "SC Elsewhere")
		assert visits.make_task(claim.name).service_address == "SC Elsewhere"
