# License: MIT
"""Checks of the Case path bar on a real ERPNext site: the path of a case read from each record in its chain (the Issue, the
Warranty Claim, its Sales Order, the Delivery Note and the visit), the step that is next as the records change, a record in no
case, the steps a user may not read, and "Book visit" on an Issue, which opens the visit of the case's claim and makes that claim
only when the visit is saved.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_case_path

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note
from frappe.tests import IntegrationTestCase

from hub_erp.service import billing, case_path, claims, solve_remotely, visits
from hub_erp.service.__tests__.test_live_billing import BELT, make_task, new_claim, part, price, receive
from hub_erp.service.__tests__.test_live_claims import (
	COMPANY,
	CUSTOMER,
	OTHER_UNIT,
	UNIT,
	as_user,
	cover,
	make_issue,
	make_masters,
)

VIEWER = "cp-viewer@example.com"


def states(path):
	return [(step["key"], step["state"]) for step in path["steps"]]


def make_viewer(roles):
	if not frappe.db.exists("User", VIEWER):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": VIEWER,
				"first_name": "Viewer",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()


def case_with_a_submitted_order():
	"""The design's example: an Issue, its claim with a covered item, and a submitted Sales Order. Nothing is shipped."""
	issue = make_issue(serial_no=UNIT).insert()
	claim = claims.make_warranty_claim(issue.name)
	claim.append("parts", part(item_code=BELT, qty=1, covered=1))
	claim.insert()
	order = billing.make_sales_order(claim.name).insert()
	order.submit()
	return issue, claim, order


class TestCasePathLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)
		receive(BELT, 20, 40)
		price(BELT, 60)

	def test_a_case_with_a_submitted_order_has_shipping_next_and_a_visit_only_if_needed(self):
		issue, claim, order = case_with_a_submitted_order()
		path = case_path.case_path("Issue", issue.name)
		assert path["claim"] == claim.name and path["next"] == "shipped"
		assert states(path) == [
			("case", "done"),
			("claim", "done"),
			("order", "done"),
			("shipped", "next"),
			("visit", "optional"),
		]
		records = {step["key"]: step["name"] for step in path["steps"]}
		assert (records["case"], records["claim"], records["order"]) == (issue.name, claim.name, order.name)
		assert [step["key"] for step in path["steps"] if step["this"]] == ["case"]

	def test_every_record_of_the_chain_gives_the_same_path_and_marks_itself(self):
		issue, claim, order = case_with_a_submitted_order()
		visit = make_task(claim)
		note = make_delivery_note(order.name)
		note.insert()
		for doctype, name, key in (
			("Issue", issue.name, "case"),
			("Warranty Claim", claim.name, "claim"),
			("Sales Order", order.name, "order"),
			("Delivery Note", note.name, "shipped"),
			("Task", visit.name, "visit"),
		):
			path = case_path.case_path(doctype, name)
			assert path["claim"] == claim.name, doctype
			assert [step["key"] for step in path["steps"] if step["this"]] == [key], doctype

	def test_a_visit_that_is_booked_is_next_after_the_items_have_gone_out(self):
		issue, claim, order = case_with_a_submitted_order()
		visit = make_task(claim)
		path = case_path.case_path("Issue", issue.name)
		assert states(path)[3:] == [("shipped", "next"), ("visit", "todo")]
		assert path["steps"][-1]["name"] == visit.name
		note = make_delivery_note(order.name)
		note.insert()
		note.submit()
		path = case_path.case_path("Issue", issue.name)
		assert states(path)[2:] == [("order", "done"), ("shipped", "done"), ("visit", "next")]
		assert (path["steps"][-1]["name"], path["steps"][-1]["action"]) == (visit.name, "finish_visit")
		assert [step["name"] for step in path["steps"]][3] == note.name

	def test_a_claim_that_shipped_everything_and_closed_has_no_next_step(self):
		issue, claim, order = case_with_a_submitted_order()
		note = make_delivery_note(order.name)
		note.insert()
		note.submit()
		assert frappe.db.get_value("Warranty Claim", claim.name, "status") == "Closed"
		path = case_path.case_path("Warranty Claim", claim.name)
		assert path["next"] is None
		assert states(path) == [
			("case", "done"),
			("claim", "done"),
			("order", "done"),
			("shipped", "done"),
			("visit", "optional"),
		]

	def test_items_on_no_order_make_the_order_the_next_step(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		path = case_path.case_path("Warranty Claim", claim.name)
		assert states(path) == [
			("claim", "done"),
			("order", "next"),
			("shipped", "todo"),
			("visit", "optional"),
		]
		assert path["steps"][1]["action"] == "make_order"

	def test_a_draft_order_is_to_be_submitted(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		order = billing.make_sales_order(claim.name).insert()
		step = case_path.case_path("Warranty Claim", claim.name)["steps"][1]
		assert (step["state"], step["action"], step["name"]) == ("next", "submit_order", order.name)

	def test_a_claim_with_no_item_has_a_case_a_claim_and_a_visit(self):
		issue = make_issue(serial_no=UNIT).insert()
		claims.make_warranty_claim(issue.name).insert()
		assert states(case_path.case_path("Issue", issue.name)) == [
			("case", "done"),
			("claim", "done"),
			("visit", "optional"),
		]

	def test_a_sales_order_of_no_claim_and_an_issue_with_no_claim_have_no_path(self):
		issue = make_issue(serial_no=UNIT).insert()
		assert case_path.case_path("Issue", issue.name) is None
		_, _, order = case_with_a_submitted_order()
		plain = frappe.get_doc(
			{
				"doctype": "Sales Order",
				"customer": CUSTOMER,
				"company": COMPANY,
				"delivery_date": frappe.utils.add_days(frappe.utils.nowdate(), 5),
				"items": [{"item_code": BELT, "qty": 1, "rate": 60}],
			}
		).insert()
		assert plain.warranty_claim is None
		assert case_path.case_path("Sales Order", plain.name) is None

	def test_a_cancelled_claim_is_not_the_cases_claim(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		frappe.db.set_value("Warranty Claim", claim.name, "status", "Cancelled")
		assert case_path.case_path("Issue", issue.name) is None

	def test_a_doctype_outside_the_chain_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			case_path.case_path("Customer", CUSTOMER)

	def test_a_step_whose_records_the_user_may_not_read_is_hidden_and_never_next(self):
		_, claim, _ = case_with_a_submitted_order()
		make_viewer(["Maintenance User"])
		with as_user(VIEWER):
			path = case_path.case_path("Warranty Claim", claim.name)
		hidden = [step["key"] for step in path["steps"] if step["state"] == "hidden"]
		assert hidden, "Maintenance User should lack the right to read at least one record of the chain"
		assert all(step["name"] is None for step in path["steps"] if step["state"] == "hidden")
		assert path["next"] not in hidden

	def test_book_visit_on_an_issue_with_no_claim_closed_without_saving_leaves_no_claim_and_solved_remotely_works(
		self,
	):
		issue = make_issue(serial_no=UNIT).insert()
		visit = visits.make_task_of_issue(issue.name)
		assert visit.is_new() and (visit.issue, visit.customer, visit.serial_no) == (
			issue.name,
			CUSTOMER,
			UNIT,
		)
		assert frappe.db.count("Warranty Claim", {"issue": issue.name}) == 0
		assert case_path.case_path("Issue", issue.name) is None
		assert solve_remotely.solve(issue.name, "Reset the console.")["status"] == "Closed"

	def test_saving_the_visit_booked_on_an_issue_with_no_claim_makes_exactly_one_claim_linked_to_both(self):
		issue = make_issue(serial_no=UNIT).insert()
		first = visits.make_task_of_issue(issue.name)
		second = visits.make_task_of_issue(issue.name)
		first.insert()
		claim = claims.open_claim_of(issue.name)
		assert claim and first.warranty_claim == claim and not first.make_claim
		assert frappe.db.get_value("Warranty Claim", claim, "issue") == issue.name
		second.insert()
		assert second.warranty_claim == claim
		assert frappe.db.count("Warranty Claim", {"issue": issue.name}) == 1
		assert visits.make_task_of_issue(issue.name).warranty_claim == claim

	def test_items_on_a_quotation_only_are_ordered_from_that_quotation(self):
		claim = new_claim([part(item_code=BELT, qty=1)])
		quotation = billing.make_quotation(claim.name).insert()
		step = case_path.case_path("Warranty Claim", claim.name)["steps"][1]
		assert (step["state"], step["action"], step["name"]) == ("next", "submit_quotation", quotation.name)
		quotation.submit()
		step = case_path.case_path("Warranty Claim", claim.name)["steps"][1]
		assert (step["state"], step["action"], step["doctype"], step["name"]) == (
			"next",
			"order_quotation",
			"Quotation",
			quotation.name,
		)
