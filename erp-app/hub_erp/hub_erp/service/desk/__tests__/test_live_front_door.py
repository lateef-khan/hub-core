# License: MIT
"""Checks of the service front door on a real ERPNext site: the Service Desk Workspace and its cards, the Role
Profile, the Connections of Customer and Serial No, the Task form's tabs, and what Ctrl+K finds.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.desk.__tests__.test_live_front_door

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

from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.notifications import get_open_count
from frappe.tests import IntegrationTestCase
from frappe.utils.global_search import search, sync_global_search

from hub_erp.service.desk.apply import apply_service_desk
from hub_erp.service.desk.role_profile import ROLES, ROLE_PROFILE

COMPANY = "Test Company"
CUSTOMER = "FD Customer"
ITEM = "FD-TREADMILL"
UNIT = "FD-UNIT-1"
PHONE = "+1 512 555 0142"


def make_masters():
	frappe.set_user("Administrator")
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_serial_no": 1,
			}
		).insert()
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER}).insert()
	if not frappe.db.exists("Serial No", UNIT):
		frappe.get_doc(
			{
				"doctype": "Serial No",
				"serial_no": UNIT,
				"item_code": ITEM,
				"company": COMPANY,
				"customer": CUSTOMER,
			}
		).insert()
	if not frappe.db.exists("RMA Type", "Repair"):
		frappe.get_doc({"doctype": "RMA Type", "rma_type": "Repair", "outcome": "Repair"}).insert()


def connections(doctype, name):
	"""The counts the Connections tab shows: linked DocType to number of documents."""
	rows = get_open_count(doctype, name)["count"]["external_links_found"]
	return {row["doctype"]: row["count"] for row in rows}


def found(text, doctype):
	sync_global_search()
	return [row.name for row in search(text, limit=50, doctype=doctype)]


class TestFrontDoorLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def test_a_second_run_changes_nothing(self):
		self.assertEqual(apply_service_desk(), [])

	def test_the_service_desk_is_a_workspace_of_the_module_and_the_home_of_the_support_team(self):
		workspace = frappe.get_doc("Workspace", "Service Desk")
		self.assertEqual((workspace.module, workspace.public), ("Quality Management", 1))
		self.assertEqual(len(workspace.number_cards), 5)
		self.assertEqual(len(workspace.quick_lists), 2)
		self.assertEqual(len(workspace.shortcuts), 6)
		self.assertEqual(frappe.db.get_value("Role", "Support Team", "home_page"), "desk/service-desk")

	def test_the_open_cases_card_counts_a_new_issue(self):
		card = frappe.get_doc("Number Card", "Open cases")
		before = get_result(card, [])

		frappe.get_doc({"doctype": "Issue", "subject": "Belt slips", "customer": CUSTOMER}).insert()

		self.assertEqual(get_result(card, []), before + 1)

	def test_the_service_agent_profile_holds_the_four_roles(self):
		roles = frappe.get_all("Has Role", filters={"parent": ROLE_PROFILE}, pluck="role")
		self.assertCountEqual(roles, ROLES)

	def test_a_customer_page_counts_its_units_and_a_unit_page_counts_its_cases(self):
		customer = connections("Customer", CUSTOMER)
		self.assertEqual(customer["Serial No"], 1)
		self.assertTrue({"RMA", "Task", "Warranty Coverage"} <= customer.keys())

		frappe.get_doc(
			{"doctype": "Issue", "subject": "Belt slips", "customer": CUSTOMER, "serial_no": UNIT}
		).insert()
		frappe.get_doc(
			{
				"doctype": "RMA",
				"customer": CUSTOMER,
				"company": COMPANY,
				"items": [{"serial_no": UNIT, "rma_type": "Repair"}],
			}
		).insert()
		unit = connections("Serial No", UNIT)
		self.assertEqual(unit["Issue"], 1)
		self.assertEqual(unit["RMA"], 1)
		self.assertTrue({"Warranty Claim", "Task", "Warranty Coverage"} <= unit.keys())

	def test_the_visit_sections_are_in_the_first_tab_of_the_task(self):
		fieldnames = [df.fieldname for df in frappe.get_meta("Task").fields]
		first_tab_break = next(
			index for index, df in enumerate(frappe.get_meta("Task").fields) if df.fieldtype == "Tab Break"
		)
		for fieldname in ("section_service_visit", "warranty_claim", "customer", "section_service_result"):
			self.assertLess(fieldnames.index(fieldname), first_tab_break, fieldname)

	def test_a_phone_number_without_spaces_finds_the_customer_and_the_contact(self):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Jane",
				"phone_nos": [{"phone": PHONE, "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": CUSTOMER}],
			}
		).insert()
		customer = frappe.get_doc("Customer", CUSTOMER)
		customer.customer_primary_contact = contact.name
		customer.save()

		self.assertEqual(customer.phone_digits, "15125550142 5125550142")
		self.assertIn(CUSTOMER, found("5125550142", "Customer"))
		self.assertIn(contact.name, found("5125550142", "Contact"))
		self.assertIn(CUSTOMER, found(PHONE, "Customer"))

	def test_a_unit_is_found_by_its_owner(self):
		self.assertIn(UNIT, found(CUSTOMER, "Serial No"))

	def test_a_claim_is_found_by_its_unit_and_by_its_number(self):
		claim = frappe.get_doc(
			{"doctype": "Warranty Claim", "customer": CUSTOMER, "complaint": "Belt slips.", "serial_no": UNIT}
		).insert()

		self.assertIn(claim.name, found(UNIT, "Warranty Claim"))
		self.assertIn(claim.name, found(claim.name, "Warranty Claim"))
