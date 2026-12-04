# License: MIT
"""Checks of intake and order on a real ERP site: an Issue that names a unit, the Warranty Claim made from
it, what the coverage says on both, and the parts table.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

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
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from hub_erp.ai_agents.__tests__.live_agent import DRAFT, READ, make_agent
from hub_erp.service import claims, coverage, warranty_gate
from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.types.component_end import ComponentEnd

COMPANY = "Test Company"
CUSTOMER = "SC Customer"
ITEM = "SC-TREADMILL"
PART = "SC-BELT"
LOOSE = "SC-CLIP"  # a part that no component lists
PARTS_COMPONENT = "SC Parts"
WORK_COMPONENT = "SC Work"
UNIT = "SC-UNIT-1"
OTHER_UNIT = "SC-UNIT-2"
BARE_UNIT = "SC-UNIT-3"
OUTSIDER = "sc-outsider@example.com"
# What an AI agent that drafts on the service side reads: rights a company app gives it (`hub_erp_agent_rights`).
SERVICE_AGENT_READS = dict.fromkeys(
	(
		"Serial No",
		"Customer",
		"Item",
		"Warranty Coverage",
		"Warranty Component",
		"Contact",
		"Address",
		"Company",
	),
	READ,
)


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


def make_component(name, items=()):
	if not frappe.db.exists("Warranty Component", name):
		frappe.get_doc({"doctype": "Warranty Component", "component_name": name}).insert()
	for item_code in items:
		list_item(name, item_code)


def list_item(component, item_code):
	"""The Item is listed in the component, once."""
	doc = frappe.get_doc("Warranty Component", component)
	if item_code not in [row.item_code for row in doc.items]:
		doc.append("items", {"item_code": item_code})
		doc.save()


def make_masters():
	frappe.set_user("Administrator")
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER}).insert()
	make_item(ITEM, serial=True)
	make_item(PART)
	make_item(LOOSE)
	make_component(PARTS_COMPONENT, [PART])
	make_component(WORK_COMPONENT)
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
	"""A submitted coverage of the unit that began 100 days ago, as a company's sync would register it: the parts
	component and the work component each end these days from today."""
	coverage.register(
		coverage_item=ITEM,
		start_date=add_days(nowdate(), -100),
		serial_no=serial_no,
		customer=CUSTOMER,
		components=component_ends(parts_days, labor_days),
	)


def component_ends(parts_days, labor_days):
	"""The parts and the work component ending these days from today, as Components rows."""
	return [
		ComponentEnd(component=PARTS_COMPONENT, end_date=getdate(add_days(nowdate(), parts_days))),
		ComponentEnd(component=WORK_COMPONENT, end_date=getdate(add_days(nowdate(), labor_days))),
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
			("Support Settings", "unlisted_parts_component"),
			("Support Settings", "free_replacement_component"),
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

	def test_a_line_is_covered_by_the_component_that_lists_its_item_while_that_component_covers_the_unit(
		self,
	):
		assert warranty_gate.line_covered(UNIT, PART) == 1
		assert warranty_gate.line_covered(OTHER_UNIT, PART) == 1
		assert warranty_gate.line_covered(BARE_UNIT, PART) == 0

	def test_a_part_in_no_component_is_covered_only_when_the_setting_names_a_component_that_covers_the_unit(
		self,
	):
		assert warranty_gate.line_covered(UNIT, LOOSE) == 0
		frappe.db.set_single_value("Support Settings", "unlisted_parts_component", PARTS_COMPONENT)
		try:
			assert warranty_gate.line_covered(UNIT, LOOSE) == 1
			assert warranty_gate.line_covered(BARE_UNIT, LOOSE) == 0
		finally:
			frappe.db.set_single_value("Support Settings", "unlisted_parts_component", None)

	def test_a_covered_line_is_counted_on_the_day_of_the_complaint(self):
		line = {"action": "Add", "item_code": PART, "qty": 1, "covered": 1}
		make_claim(serial_no=UNIT, parts=[line]).insert()
		with self.assertRaises(frappe.ValidationError):
			# the coverage had not started 400 days ago
			make_claim(serial_no=UNIT, complaint_date=add_days(nowdate(), -400), parts=[line]).insert()

	def test_the_sentence_for_the_forms_names_each_component(self):
		answer = claims.coverage_of(UNIT)
		assert answer["covered"] == 1
		assert f"{PARTS_COMPONENT} covered until" in answer["line"]
		assert f"{WORK_COMPONENT} coverage ended on" in answer["line"]
		bare = claims.coverage_of(BARE_UNIT)
		assert (bare["covered"], bare["line"]) == (0, "No coverage.")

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
		agent = make_agent("claims-test", {"Issue": DRAFT, "Warranty Claim": DRAFT, **SERVICE_AGENT_READS})
		with as_user(agent):
			issue = make_issue(serial_no=UNIT).insert()
			made = claims.make_warranty_claim(issue.name)
			made.append("parts", {"action": "Add", "item_code": PART, "qty": 1})
			saved = made.insert()
		assert (saved.owner, saved.docstatus) == ("hub-ai-claims-test@erp.invalid", 0)
		assert frappe.db.get_value("Warranty Claim", saved.name, "workflow_state") == "Proposed"
