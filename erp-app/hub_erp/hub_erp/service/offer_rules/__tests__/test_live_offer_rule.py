# License: MIT
"""Checks of the "Offer in Turn" rule type on a real ERPNext site, with Frappe's own Assignment Rule code.

The first test is the guard for a Frappe update: it runs Frappe's real save-time `apply` with an offer rule turned on and
fails if Frappe runs the rule, as it would if Frappe renamed the methods `offer_rule.OfferInTurn` changes.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe mocked). On a
bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.offer_rules.__tests__.test_live_offer_rule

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

from frappe.automation.doctype.assignment_rule import assignment_rule
from frappe.cache_manager import clear_doctype_map
from frappe.desk.form import assign_to
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.contractors import offers, settings
from hub_erp.service.offer_rules import runner

RULE = "Assignment Rule"
OFFER = "Assignment Offer"
CONTRACTOR = "OR Contractor"
BRAND = "OR Brand"
MODEL = "OR-MODEL"
OTHER_MODEL = "OR-OTHER"
CUSTOMER = "OR Customer"
TECHNICIAN = "or-technician@example.com"
CLERK = "or-clerk@example.com"
LEAD = "or-lead@example.com"
OFFER_RULE = "OR offer to contractors"
PERSON_RULE = "OR give to the lead"
RARE_SKILL = "OR skill no one has"


def ensure(doctype, name, values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	return name


def make_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": "Projects User"}],
			}
		).insert(ignore_permissions=True)


def todos(task):
	return sorted(
		(row.allocated_to, row.status)
		for row in frappe.get_all(
			"ToDo",
			filters={"reference_type": "Task", "reference_name": task},
			fields=["allocated_to", "status"],
		)
	)


def run_merged_job_now(job, keys, queue, note=""):
	"""What the merged job does after the save commits, done at once, so the test sees it."""
	for key in keys:
		frappe.get_attr(job)(key, [note])


class TestOfferRuleLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		apply_service_fields()
		seed_service()
		ensure("Brand", BRAND, {"brand": BRAND})
		item_group = frappe.db.get_value("Item Group", {"is_group": 0})
		for code, brand in ((MODEL, BRAND), (OTHER_MODEL, None)):
			ensure(
				"Item",
				code,
				{"item_code": code, "item_group": item_group, "stock_uom": "Nos", "brand": brand},
			)
		ensure("Customer", CUSTOMER, {"customer_name": CUSTOMER})
		ensure(
			"Supplier",
			CONTRACTOR,
			{
				"supplier_name": CONTRACTOR,
				"supplier_group": settings.contractor_group(),
				"email_id": "jobs@or-contractor.example.com",
			},
		)
		for email in (TECHNICIAN, CLERK, LEAD):
			make_user(email)

	def tearDown(self):
		# The tests share one transaction, rolled back at the end: each test's rules go now, and the caches of the rules
		# must not keep them.
		for name in (OFFER_RULE, PERSON_RULE):
			if frappe.db.exists(RULE, name):
				frappe.delete_doc(RULE, name, force=True)
		frappe.clear_cache(doctype=RULE)
		clear_doctype_map(RULE, "Task")
		clear_doctype_map(RULE, runner.offer_rules_key("Task"))
		super().tearDown()

	def offer_rule(self, **values):
		rule = frappe.get_doc(
			{
				"doctype": RULE,
				"name": OFFER_RULE,
				"document_type": "Task",
				"rule": "Offer in Turn",
				"priority": 10,
				"description": "Offer the visit to the contractors in turn",
				"offer_party_type": "Supplier",
				"offer_candidates": "Contractors",
				"offer_by_itself": 1,
				"offer_reply_days": 1,
				"offer_after_limit": "A person",
				"offer_max_offers": 1,
				**values,
			}
		).insert()
		frappe.clear_cache(doctype=RULE)
		return rule

	def visit(self, item_code=MODEL):
		claim = frappe.get_doc(
			{
				"doctype": "Warranty Claim",
				"customer": CUSTOMER,
				"complaint": "Belt slips.",
				"item_code": item_code,
			}
		).insert()
		return frappe.get_doc(
			{"doctype": "Task", "subject": "OR visit", "warranty_claim": claim.name, "item_code": item_code}
		).insert()

	def test_frappe_skips_an_enabled_offer_rule_on_a_save_and_leaves_every_todo_as_it_is(self):
		# A close condition that holds would have Frappe close every ToDo of the Task, if Frappe ran the rule.
		self.offer_rule(close_condition="1")
		task = frappe.get_doc({"doctype": "Task", "subject": "OR project task"}).insert()
		assign_to.add(
			{"assign_to": [TECHNICIAN], "doctype": "Task", "name": task.name, "description": "Visit"}
		)
		assign_to.add({"assign_to": [CLERK], "doctype": "Task", "name": task.name, "description": "Check"})
		frappe.db.set_value("ToDo", {"reference_name": task.name, "allocated_to": CLERK}, "status", "Closed")

		task.reload()
		task.description = "Saved again"
		task.save()
		assignment_rule.apply(doc=task)

		self.assertEqual(todos(task.name), [(CLERK, "Closed"), (TECHNICIAN, "Open")])

	def test_an_offer_rule_saves_without_frappes_condition_and_days_and_frappes_own_rule_still_needs_them(
		self,
	):
		rule = self.offer_rule()

		self.assertEqual((rule.assign_condition, len(rule.assignment_days), len(rule.users)), (None, 0, 0))
		self.assertEqual(rule.offer_party_field, "contractor")
		self.assertEqual([row.step for row in rule.offer_steps], ["Preferred", "Area", "Skills", "Price"])
		with self.assertRaises(frappe.MandatoryError):
			frappe.get_doc(
				{
					"doctype": RULE,
					"name": "OR round robin",
					"document_type": "Task",
					"rule": "Round Robin",
					"description": "x",
					"users": [{"user": LEAD}],
					"disabled": 1,
				}
			).insert()

	def test_the_rule_types_are_frappes_own_then_offer_in_turn(self):
		options = frappe.get_meta(RULE).get_field("rule").options.split("\n")

		self.assertEqual(options[-1], "Offer in Turn")
		self.assertIn("Round Robin", options)

	def test_a_visit_with_a_todo_is_offered_and_the_hourly_job_expires_the_offer(self):
		self.offer_rule()
		with mock.patch.object(offers, "run_soon", side_effect=run_merged_job_now):
			task = self.visit()
		assign_to.add(
			{"assign_to": [TECHNICIAN], "doctype": "Task", "name": task.name, "description": "Visit"}
		)

		with mock.patch.object(offers, "run_soon", side_effect=run_merged_job_now):
			task.reload()
			task.description = "Saved with a technician's ToDo"
			task.save()

		(offer,) = frappe.get_all(
			OFFER, filters={"reference_name": task.name}, fields=["name", "party_type", "party", "status"]
		)
		self.assertEqual((offer.party_type, offer.party, offer.status), ("Supplier", CONTRACTOR, "Offered"))
		self.assertEqual(todos(task.name), [(TECHNICIAN, "Open")])

		frappe.db.set_value(OFFER, offer.name, "reply_by", add_to_date(now_datetime(), hours=-1))
		with mock.patch.object(frappe.db, "commit"):
			runner.expire_offers()

		self.assertEqual(frappe.db.get_value(OFFER, offer.name, "status"), "Expired")
		self.assertEqual(frappe.db.get_value("Task", task.name, "assignment_status"), "Needs a Person")

	def test_a_condition_can_read_the_brand_of_the_visits_model(self):
		self.offer_rule(assign_condition=f'value("Item", item_code, "brand") == "{BRAND}"')

		with mock.patch.object(offers, "run_soon", side_effect=run_merged_job_now):
			branded = self.visit(MODEL)
			other = self.visit(OTHER_MODEL)

		self.assertEqual(frappe.db.count(OFFER, {"reference_name": branded.name}), 1)
		self.assertEqual(frappe.db.count(OFFER, {"reference_name": other.name}), 0)

	def test_when_no_one_takes_the_visit_the_person_rule_gives_it_to_the_lead(self):
		frappe.get_doc(
			{
				"doctype": RULE,
				"name": PERSON_RULE,
				"document_type": "Task",
				"rule": "Round Robin",
				"description": "Needs a person: {{ subject }}",
				"assign_condition": "0",
				"assignment_days": [{"day": "Monday"}],
				"users": [{"user": LEAD}],
				"disabled": 1,
			}
		).insert()
		# A rule that offers only to those with a skill no contractor has sends the visit to a person at once.
		ensure("Service Skill", RARE_SKILL, {"skill_name": RARE_SKILL})
		self.offer_rule(
			offer_person_rule=PERSON_RULE, offer_preferred=0, offer_others=1, offer_skill=RARE_SKILL
		)

		with mock.patch.object(offers, "run_soon", side_effect=run_merged_job_now):
			task = self.visit()

		self.assertEqual(frappe.get_all(OFFER, filters={"reference_name": task.name}, pluck="party"), [])
		self.assertEqual(frappe.db.get_value("Task", task.name, "assignment_status"), "Needs a Person")
		self.assertEqual(todos(task.name), [(LEAD, "Open")])
