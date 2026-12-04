# License: MIT
"""Checks of the item picker's calls on a real ERP site: the picker's BOM, what the picked items cost, and the Warranty
Claim and Sales Order that Send items makes in one step. They run as a person with the roles of a person who takes the call (see ROLES).

They need a bench, so they are skipped where the framework is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_send_items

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

from hub_erp.service import send_items
from hub_erp.service.__tests__.test_live_billing import BELT, BOARD, price, receive
from hub_erp.service.__tests__.test_live_claims import (
	BARE_UNIT,
	COMPANY,
	CUSTOMER,
	ITEM,
	PARTS_COMPONENT,
	UNIT,
	as_user,
	cover,
	make_issue,
	make_item,
	make_masters,
)

REP = "ssi-rep@example.com"
# The four roles the ERP spreads the service work over, and Stock Manager, which lets the person register a Serial No
# (a company app gives its service staff that right as it chooses; Hub Core gives none).
ROLES = ("Support Team", "Maintenance User", "Projects User", "Stock User", "Stock Manager")


def make_rep():
	if frappe.db.exists("User", REP):
		return
	frappe.get_doc(
		{
			"doctype": "User",
			"email": REP,
			"first_name": "Rep",
			"send_welcome_email": 0,
			"roles": [{"role": role} for role in ROLES],
		}
	).insert()


def make_bom():
	"""The default BOM of the model: the belt, once."""
	existing = frappe.db.get_value("BOM", {"item": ITEM, "docstatus": 1, "is_active": 1}, "name")
	if existing:
		return existing
	bom = frappe.get_doc(
		{
			"doctype": "BOM",
			"item": ITEM,
			"company": COMPANY,
			"quantity": 1,
			"items": [{"item_code": BELT, "qty": 1}],
		}
	).insert()
	return bom.submit().name


class TestSendItemsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		make_rep()
		make_item(BOARD)
		# The board is in no component, so this component covers it.
		frappe.db.set_single_value("Support Settings", "unlisted_parts_component", PARTS_COMPONENT)
		cover(UNIT, parts_days=365, labor_days=-1)
		receive(BELT, 20, 40)
		receive(BOARD, 20, 100)
		price(BELT, 60)
		price(BOARD, 249)
		cls.bom = make_bom()

	def test_the_picker_opens_on_the_default_bom_of_the_serials_model(self):
		with as_user(REP):
			assert send_items.picker_filters(UNIT) == {"bom": self.bom}

	def test_a_picker_with_no_serial_lists_every_item(self):
		with as_user(REP):
			assert send_items.picker_filters(None) == {"bom": ""}

	def test_items_for_a_covered_serial_are_covered_and_cost_the_warranty_what_they_cost_in_stock(self):
		with as_user(REP):
			answer = send_items.quote(
				[{"item_code": BELT, "qty": 2}, {"item_code": BOARD, "qty": 1}], UNIT, CUSTOMER
			)
		assert [(line["item_code"], line["covered"], line["amount"]) for line in answer["lines"]] == [
			(BELT, True, 0),
			(BOARD, True, 0),
		]
		assert answer["warranty_cost"] == 2 * 40 + 100
		assert answer["customer_pays"] == 0

	def test_items_for_a_serial_with_no_coverage_are_charged_at_the_selling_price(self):
		with as_user(REP):
			answer = send_items.quote([{"item_code": BELT, "qty": 2}], BARE_UNIT, CUSTOMER)
		assert [(line["covered"], line["amount"]) for line in answer["lines"]] == [(False, 120)]
		assert (answer["warranty_cost"], answer["customer_pays"]) == (0, 120)

	def test_a_quote_makes_no_record(self):
		before = frappe.db.count("Warranty Claim")
		with as_user(REP):
			send_items.quote([{"item_code": BELT, "qty": 1}], UNIT, CUSTOMER)
		assert frappe.db.count("Warranty Claim") == before

	def test_send_makes_the_claim_with_the_items_and_a_draft_order_for_them(self):
		issue = make_issue(serial_no=UNIT).insert()
		with as_user(REP):
			made = send_items.send(issue.name, [{"item_code": BELT, "qty": 2}])
		claim = frappe.get_doc("Warranty Claim", made["claim"])
		assert (claim.issue, claim.serial_no, claim.customer, claim.status) == (
			issue.name,
			UNIT,
			CUSTOMER,
			"Open",
		)
		assert [(row.item_code, row.qty, row.covered, row.action) for row in claim.parts] == [
			(BELT, 2, 1, "Add")
		]
		order = frappe.get_doc("Sales Order", made["sales_order"])
		assert order.docstatus == 0
		assert order.warranty_claim == claim.name
		assert [(line.item_code, line.qty, line.rate, line.given_under_warranty) for line in order.items] == [
			(BELT, 2, 0, 1)
		]
		assert frappe.db.get_value("Warranty Claim", claim.name, "sales_order") == order.name

	def test_a_second_send_adds_to_the_same_claim_and_orders_only_what_is_new(self):
		issue = make_issue(serial_no=UNIT).insert()
		with as_user(REP):
			first = send_items.send(issue.name, [{"item_code": BELT, "qty": 1}])
			second = send_items.send(issue.name, [{"item_code": BOARD, "qty": 1}])
		assert second["claim"] == first["claim"]
		assert [row.item_code for row in frappe.get_doc("Warranty Claim", first["claim"]).parts] == [
			BELT,
			BOARD,
		]
		order = frappe.get_doc("Sales Order", second["sales_order"])
		assert [line.item_code for line in order.items] == [BOARD]
		assert order.name != first["sales_order"]

	def test_items_for_a_serial_with_no_coverage_are_sent_charged(self):
		issue = make_issue(serial_no=BARE_UNIT).insert()
		with as_user(REP):
			made = send_items.send(issue.name, [{"item_code": BELT, "qty": 1}])
		line = frappe.get_doc("Sales Order", made["sales_order"]).items[0]
		assert (line.rate, line.given_under_warranty) == (60, 0)

	def test_a_closed_case_a_case_with_no_customer_and_a_bad_quantity_are_refused(self):
		closed = make_issue(serial_no=UNIT, status="Closed").insert()
		anonymous = make_issue(customer=None).insert()
		open_case = make_issue(serial_no=UNIT).insert()
		with as_user(REP):
			with self.assertRaises(frappe.ValidationError):
				send_items.send(closed.name, [{"item_code": BELT, "qty": 1}])
			with self.assertRaises(frappe.ValidationError):
				send_items.send(anonymous.name, [{"item_code": BELT, "qty": 1}])
			with self.assertRaises(frappe.ValidationError):
				send_items.send(open_case.name, [{"item_code": BELT, "qty": 0}])
			with self.assertRaises(frappe.ValidationError):
				send_items.send(open_case.name, [])
		assert not frappe.db.exists(
			"Warranty Claim", {"issue": ("in", [closed.name, anonymous.name, open_case.name])}
		)
