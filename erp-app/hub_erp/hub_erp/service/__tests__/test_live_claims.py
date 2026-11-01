# License: MIT
"""Checks of intake and order on a real ERPNext site: an Issue that names a unit, the Warranty Claim made from
it, what the coverage says on both, and the parts table.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_claims

Everything the tests make is rolled back at the end.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from hub_erp.service import claims, coverage, terms
from hub_erp.service.agent_access.rights import USER as AGENT
from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.types.component_end import ComponentEnd

COMPANY = "Test Company"
CUSTOMER = "SC Customer"
ITEM = "SC-TREADMILL"
PART = "SC-BELT"
UNIT = "SC-UNIT-1"
OTHER_UNIT = "SC-UNIT-2"
BARE_UNIT = "SC-UNIT-3"
OUTSIDER = "sc-outsider@example.com"


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def make_item(code, serial=False):
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_serial_no": int(serial),
			}
		).insert()


def make_serial(serial_no):
	if not frappe.db.exists("Serial No", serial_no):
		frappe.get_doc(
			{"doctype": "Serial No", "serial_no": serial_no, "item_code": ITEM, "company": COMPANY}
		).insert()


def make_masters():
	frappe.set_user("Administrator")
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER}).insert()
	make_item(ITEM, serial=True)
	make_item(PART)
	for serial_no in (UNIT, OTHER_UNIT, BARE_UNIT):
		make_serial(serial_no)
	if not frappe.db.exists("User", OUTSIDER):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": OUTSIDER,
				"first_name": "Outsider",
				"send_welcome_email": 0,
				"roles": [{"role": "Stock User"}],
			}
		).insert()


def cover(serial_no, parts_days, labor_days):
	"""A submitted coverage of the unit that began 100 days ago, as a company's sync would register it. The end
	days count from today."""
	coverage.register(
		coverage_item=ITEM,
		start_date=add_days(nowdate(), -100),
		serial_no=serial_no,
		customer=CUSTOMER,
		components=default_ends(parts_days, labor_days),
	)


def default_ends(parts_days, labor_days):
	"""The default Parts and Labor ending these days from today, as Components rows."""
	defaults = terms.default_components()
	return [
		ComponentEnd(component=defaults.parts, end_date=getdate(add_days(nowdate(), parts_days))),
		ComponentEnd(component=defaults.labor, end_date=getdate(add_days(nowdate(), labor_days))),
	]


def make_issue(**values):
	return frappe.get_doc(
		{"doctype": "Issue", "subject": "Belt slips", "customer": CUSTOMER, "company": COMPANY, **values}
	)


def make_claim(**values):
	return frappe.get_doc(
		{
			"doctype": "Warranty Claim",
			"customer": CUSTOMER,
			"company": COMPANY,
			"complaint": "Belt slips.",
			**values,
		}
	)


class TestClaimsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)

	def test_the_fields_the_table_and_the_sla_switch_are_made_and_a_second_run_changes_nothing(self):
		for doctype, fieldname in (
			("Issue", "serial_no"),
			("Issue", "item_code"),
			("Warranty Claim", "issue"),
			("Warranty Claim", "sales_order"),
			("Warranty Claim", "parts_covered"),
			("Warranty Claim", "labor_covered"),
			("Warranty Claim", "parts"),
		):
			assert frappe.get_meta(doctype).has_field(fieldname), (doctype, fieldname)
		assert frappe.get_meta("Warranty Claim").get_field("parts").options == "Warranty Claim Part"
		apply_service_fields()
		assert seed_service() == []

	def test_the_sla_switch_turns_on_with_the_first_setup_and_stays_as_the_user_leaves_it(self):
		frappe.db.delete("Singles", {"doctype": "Support Settings", "field": "warranty_starts_on"})
		frappe.db.set_single_value("Support Settings", "track_service_level_agreement", 0)
		assert seed_service() == ["warranty_starts_on", "track_service_level_agreement"]
		assert frappe.db.get_single_value("Support Settings", "track_service_level_agreement") == 1
		frappe.db.set_single_value("Support Settings", "track_service_level_agreement", 0)
		assert seed_service() == []
		assert frappe.db.get_single_value("Support Settings", "track_service_level_agreement") == 0

	def test_the_issue_takes_the_item_of_its_unit_and_the_claim_made_from_it_keeps_the_link(self):
		issue = make_issue(serial_no=UNIT).insert()
		assert issue.item_code == ITEM
		made = claims.make_warranty_claim(issue.name)
		assert (made.issue, made.serial_no, made.customer, made.company) == (
			issue.name,
			UNIT,
			CUSTOMER,
			COMPANY,
		)
		assert "Belt slips" in made.complaint
		saved = made.insert()
		assert saved.status == "Open"
		assert frappe.db.get_value("Warranty Claim", saved.name, "issue") == issue.name
		connections = frappe.get_meta("Issue").get_dashboard_data()
		assert "Warranty Claim" in [item for group in connections.transactions for item in group["items"]]

	def test_a_new_claim_takes_what_the_coverage_says_and_a_person_can_change_it(self):
		new = make_claim(serial_no=UNIT).insert()
		assert (new.parts_covered, new.labor_covered) == (1, 0)
		new.labor_covered = 1
		new.save()
		assert frappe.db.get_value("Warranty Claim", new.name, "labor_covered") == 1
		assert make_claim(serial_no=OTHER_UNIT).insert().labor_covered == 1
		bare = make_claim(serial_no=BARE_UNIT).insert()
		assert (bare.parts_covered, bare.labor_covered) == (0, 0)

	def test_the_checks_follow_the_unit_when_it_changes(self):
		claim = make_claim(serial_no=BARE_UNIT).insert()
		claim.serial_no = OTHER_UNIT
		claim.save()
		assert (claim.parts_covered, claim.labor_covered) == (1, 1)

	def test_the_coverage_is_counted_on_the_day_of_the_complaint(self):
		old = make_claim(serial_no=UNIT, complaint_date=add_days(nowdate(), -400)).insert()
		assert old.parts_covered == 0  # the coverage had not started yet

	def test_the_sentence_for_the_forms_comes_from_the_same_answer(self):
		answer = claims.coverage_of(UNIT)
		assert answer["parts_covered"] == 1 and answer["labor_covered"] == 0
		assert "Parts covered until" in answer["line"] and "Labor coverage ended on" in answer["line"]
		assert claims.coverage_of(BARE_UNIT)["line"].endswith("Labor not covered.")

	def test_a_user_who_reads_neither_issues_nor_claims_is_refused(self):
		with as_user(OUTSIDER), self.assertRaises(frappe.PermissionError):
			claims.coverage_of(UNIT)

	def test_a_claim_keeps_its_parts_and_each_part_needs_a_quantity(self):
		claim = make_claim(
			serial_no=UNIT,
			parts=[
				{"action": "Add", "item_code": PART, "qty": 2, "covered": 1},
				{"action": "Remove", "item_code": PART, "qty": 1},
			],
		).insert()
		rows = frappe.get_doc("Warranty Claim", claim.name).parts
		assert [(row.action, row.item_code, row.qty, row.covered) for row in rows] == [
			("Add", PART, 2, 1),
			("Remove", PART, 1, 0),
		]
		assert rows[0].item_name == PART
		claim.parts[0].qty = 0
		with self.assertRaises(frappe.ValidationError):
			claim.save()

	def test_the_agent_opens_a_claim_from_an_issue_as_a_draft_a_person_reviews(self):
		with as_user(AGENT):
			issue = make_issue(serial_no=UNIT).insert()
			made = claims.make_warranty_claim(issue.name)
			made.append("parts", {"action": "Add", "item_code": PART, "qty": 1})
			saved = made.insert()
		assert (saved.owner, saved.docstatus) == (AGENT, 0)
		assert frappe.db.get_value("Warranty Claim", saved.name, "workflow_state") == "Proposed"
		assert (saved.parts_covered, saved.labor_covered) == (1, 0)
