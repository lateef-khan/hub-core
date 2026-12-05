# License: MIT
"""Checks of the Customer 360 summary's and search's calls on a real ERP site: the search that picks a customer, the summary's data for a
customer with no units and for one with open work, the draft each step makes, and what a user with fewer roles sees.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_customer_360

Everything the tests make is rolled back at the end.
"""

import unittest
from types import SimpleNamespace
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate
from frappe.utils.global_search import sync_global_search

from hub_erp.service import claims, coverage, customer_360, customer_summary
from hub_erp.service.__tests__.test_live_claims import (
	ITEM,
	OUTSIDER,
	as_user,
	component_ends,
	make_issue,
	make_masters,
	make_serial,
)
from hub_erp.service.rma import actions

PHONE = "+1 415 555 0987"
CHAT = "https://chat.example.com/c/42"


def make_world(tag, covered_days=365, ended_days=-30):
	"""A customer of its own, so the tests do not see each other's cases (the class is rolled back once, at the end), with
	two units: `covered` (its components to come) and `ended` (both ended)."""
	customer = f"C360 {tag}"
	if not frappe.db.exists("Customer", customer):
		frappe.get_doc({"doctype": "Customer", "customer_name": customer}).insert()
	units = []
	for name, parts_days, labor_days in (
		(f"C360-{tag}-1", covered_days, covered_days),
		(f"C360-{tag}-2", ended_days, ended_days),
	):
		make_serial(name)
		coverage.register(
			coverage_item=ITEM,
			start_date=add_days(nowdate(), -100),
			serial_no=name,
			customer=customer,
			components=component_ends(parts_days, labor_days),
		)
		frappe.db.set_value("Serial No", name, "customer", customer)
		units.append(name)
	return SimpleNamespace(customer=customer, covered=units[0], ended=units[1])


def steps_of(machines):
	return {machine["serial_no"]: machine["next"] for machine in machines}


class TestCustomer360Live(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		if not frappe.db.exists("RMA Type", "Refund"):
			frappe.get_doc({"doctype": "RMA Type", "rma_type": "Refund", "outcome": "Refund"}).insert()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_customer_with_no_units_loads_with_empty_cards(self):
		customer = frappe.get_doc({"doctype": "Customer", "customer_name": "C360 Nobody Owns"}).insert()
		result = customer_360.get(customer.name)
		self.assertEqual(result["machines"], {"rows": [], "total": 0, "next_start": None})
		self.assertEqual(result["now"], {"cases": 0, "visits": 0, "draft_rmas": 0, "orders": 0})
		self.assertEqual((result["orders"], result["chat_url"]), ([], None))
		self.assertEqual(customer_360.history_page(customer.name)["rows"], [])
		self.assertEqual(result["customer"]["name"], customer.name)

	def test_the_units_and_their_coverage_are_those_of_the_case_screen(self):
		world = make_world("Summary")
		make_issue(customer=world.customer, serial_no=world.covered).insert()
		page, summary = customer_360.get(world.customer), customer_summary.get(world.customer)
		self.assertEqual(page["customer"], summary["customer"])
		self.assertEqual(
			[(m["serial_no"], m["components"]) for m in page["machines"]["rows"]],
			[(u["serial_no"], u["components"]) for u in summary["units"]],
		)

	def test_the_units_come_a_page_at_a_time_and_the_count_is_all_of_them(self):
		world = make_world("Pages")
		first = customer_360.machines_page(world.customer, 0, 1)
		last = customer_360.machines_page(world.customer, first["next_start"], 1)
		self.assertEqual((first["total"], last["total"]), (2, 2))
		self.assertEqual(
			[row["serial_no"] for row in first["rows"] + last["rows"]], [world.covered, world.ended]
		)
		self.assertEqual((first["next_start"], last["next_start"]), (1, None))
		self.assertEqual(customer_360.get(world.customer)["machines"]["total"], 2)

	def test_a_customer_with_more_open_cases_than_one_page_of_the_summary_shows_has_them_all_counted_and_on_its_units(
		self,
	):
		world = make_world("Many")
		oldest = make_issue(customer=world.customer, serial_no=world.covered).insert()
		frappe.db.set_value("Issue", oldest.name, "modified", add_days(nowdate(), -1), update_modified=False)
		for _ in range(customer_summary.OPEN_LIMIT):
			make_issue(customer=world.customer).insert()
		page = customer_360.get(world.customer)
		self.assertEqual(page["now"]["cases"], customer_summary.OPEN_LIMIT + 1)
		self.assertEqual(
			steps_of(page["machines"]["rows"])[world.covered], {"action": "make_claim", "issue": oldest.name}
		)

	def test_an_idle_unit_offers_start_rma_and_a_unit_with_an_open_case_offers_make_claim(self):
		world = make_world("Steps")
		issue = make_issue(customer=world.customer, serial_no=world.covered).insert()
		machines = customer_360.get(world.customer)["machines"]["rows"]
		self.assertEqual(
			steps_of(machines),
			{
				world.covered: {"action": "make_claim", "issue": issue.name},
				world.ended: {"action": "start_rma"},
			},
		)
		self.assertEqual(machines[0]["case"]["name"], issue.name)

	def test_a_unit_with_a_claim_has_it_and_no_step(self):
		world = make_world("Claim")
		issue = make_issue(customer=world.customer, serial_no=world.covered).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		machine = customer_360.get(world.customer)["machines"]["rows"][0]
		self.assertEqual((machine["claim"]["name"], machine["next"]), (claim.name, None))

	def test_a_unit_on_the_line_of_a_draft_return_has_it_and_no_step(self):
		world = make_world("Return")
		rma = actions.make_rma("Serial No", world.ended)
		rma.items[0].rma_type = "Refund"
		rma.insert()
		result = customer_360.get(world.customer)
		machine = next(m for m in result["machines"]["rows"] if m["serial_no"] == world.ended)
		self.assertEqual((machine["rma"]["name"], machine["next"]), (rma.name, None))
		self.assertEqual(result["now"]["draft_rmas"], 1)

	def test_the_step_make_claim_opens_a_claim_for_the_case_and_start_rma_a_return_for_the_unit(self):
		world = make_world("Draft")
		issue = make_issue(customer=world.customer, serial_no=world.covered).insert()
		steps = steps_of(customer_360.get(world.customer)["machines"]["rows"])
		claim = claims.make_warranty_claim(steps[world.covered]["issue"])
		self.assertEqual(
			(claim.issue, claim.serial_no, claim.customer), (issue.name, world.covered, world.customer)
		)
		self.assertTrue(claim.is_new())
		rma = actions.make_rma("Serial No", world.ended)
		self.assertEqual(
			(rma.customer, [row.serial_no for row in rma.items]), (world.customer, [world.ended])
		)
		self.assertTrue(rma.is_new())

	def test_right_now_counts_the_open_case_and_the_open_order(self):
		world = make_world("Now")
		make_issue(customer=world.customer, serial_no=world.covered).insert()
		frappe.get_doc(
			{
				"doctype": "Sales Order",
				"customer": world.customer,
				"company": "Test Company",
				"delivery_date": add_days(nowdate(), 7),
				"items": [{"item_code": "SC-BELT", "qty": 1, "rate": 10}],
			}
		).insert().submit()
		result = customer_360.get(world.customer)
		self.assertEqual((result["now"]["cases"], result["now"]["orders"]), (1, 1))
		self.assertEqual(result["orders"][0]["status"], "To Deliver and Bill")

	def test_the_chat_is_the_conversation_of_the_latest_case_that_has_one(self):
		world = make_world("Chat")
		make_issue(customer=world.customer, serial_no=world.covered, conversation_url=CHAT).insert()
		self.assertEqual(customer_360.get(world.customer)["chat_url"], CHAT)

	def test_the_history_has_the_units_events_and_the_cases_without_a_unit_newest_first(self):
		world = make_world("History")
		with_unit = make_issue(
			customer=world.customer, serial_no=world.covered, subject="Belt slips"
		).insert()
		without_unit = make_issue(customer=world.customer, subject="Called about a noise").insert()
		history = customer_360.history_page(world.customer)["rows"]
		cases = {row["name"]: row for row in history if row["doctype"] == "Issue"}
		self.assertEqual(cases[with_unit.name]["serial_no"], world.covered)
		self.assertIsNone(cases[without_unit.name]["serial_no"])
		self.assertTrue(
			any(row["kind"] == "Coverage" and row["serial_no"] == world.covered for row in history)
		)
		days = [row["when"][:10] for row in history]
		self.assertEqual(days, sorted(days, reverse=True))

	def test_a_user_who_reads_only_customers_and_units_sees_no_step_for_a_unit(self):
		world = make_world("Outsider")
		make_issue(customer=world.customer, serial_no=world.covered).insert()
		with as_user(OUTSIDER):  # Stock User: reads Customer, Serial No and RMA, not Issue or Warranty Claim
			result = customer_360.get(world.customer)
		self.assertIn("Issue", result["hidden"])
		self.assertEqual([m["next"] for m in result["machines"]["rows"]], [None, None])
		self.assertEqual(result["now"]["cases"], 0)
		self.assertIsNone(result["chat_url"])

	def test_a_guest_gets_no_data_and_finds_no_one(self):
		world = make_world("Guest")
		with as_user("Guest"):
			with self.assertRaises(frappe.PermissionError):
				customer_360.get(world.customer)
			self.assertEqual(customer_360.find("C360"), [])

	# --- the search ---

	def test_a_customer_is_found_by_part_of_the_name(self):
		world = make_world("Findable Name")
		# The words search reads Global Search, which only the scheduler fills, and a test site runs no scheduler.
		sync_global_search()
		found = customer_360.find("Findable")
		self.assertEqual((found[0]["customer"], found[0]["kind"]), (world.customer, "Customer"))

	def test_a_customer_is_found_by_the_phone_of_its_contact_typed_any_way_with_its_country_code(self):
		world = make_world("Phone")
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Phone",
				"phone_nos": [{"phone": PHONE, "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": world.customer}],
			}
		).insert()

		for typed in ("+14155550987", "+1 (415) 555-0987"):
			found = customer_360.find(typed)
			self.assertEqual([row["customer"] for row in found if row["kind"] == "Contact"], [world.customer])

	def test_a_customer_is_found_by_the_serial_no_of_a_unit_and_by_the_number_of_a_case(self):
		world = make_world("Numbers")
		issue = make_issue(customer=world.customer, serial_no=world.covered).insert()
		by_unit = [row for row in customer_360.find(world.covered) if row["kind"] == "Serial No"]
		by_case = [row for row in customer_360.find(issue.name) if row["kind"] == "Issue"]
		self.assertEqual(
			[(row["customer"], row["match"]) for row in by_unit], [(world.customer, world.covered)]
		)
		self.assertEqual([(row["customer"], row["match"]) for row in by_case], [(world.customer, issue.name)])
		self.assertEqual(by_unit[0]["customer_name"], world.customer)

	def test_a_search_finds_nothing_for_text_that_names_no_one(self):
		self.assertEqual(customer_360.find("zzzz-no-such-thing"), [])
		self.assertEqual(customer_360.find("s"), [])

	def test_a_user_who_may_not_read_customers_is_shown_the_customers_id(self):
		world = make_world("Support")
		issue = make_issue(customer=world.customer, serial_no=world.covered).insert()
		# Support Team alone cannot read Customer or Serial No (the ERP's rights), but reads Issue.
		support = "c360-support@example.com"
		if not frappe.db.exists("User", support):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": support,
					"first_name": "Support",
					"send_welcome_email": 0,
					"roles": [{"role": "Support Team"}],
				}
			).insert()
		with as_user(support):
			by_case = [row for row in customer_360.find(issue.name) if row["kind"] == "Issue"]
		self.assertEqual(
			[(row["customer"], row["customer_name"]) for row in by_case], [(world.customer,) * 2]
		)
