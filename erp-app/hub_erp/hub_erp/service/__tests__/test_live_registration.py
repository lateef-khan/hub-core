# License: MIT
"""Checks of Register a serial on a real ERPNext site: the Serial No and its coverage made in one step, a serial that
exists with no owner taken over, and what is refused. They run as a person with the Service Agent's roles.

They need a bench, so they are skipped where Frappe is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_registration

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

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.service import coverage, registration
from hub_erp.service.__tests__.test_live_claims import COMPANY, CUSTOMER, as_user, make_masters
from hub_erp.service.__tests__.test_live_send_items import REP, make_rep
from hub_erp.service.dealers import settings as dealers

MODEL = "SR-TREADMILL"  # 365 days of parts coverage and 90 of labor
PLAIN = "SR-PLAIN"  # gives no coverage
OTHER = "Other Customer"
# A name no real dealer has: MariaDB names are case-blind, so a plain name could reuse a real Customer.
DEALER = "ZZ Hub ERP Test Dealer"  # a Customer of the dealer group


def make_model(code, **values):
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_serial_no": 1,
				**values,
			}
		).insert()


class TestRegistrationLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		make_rep()
		make_model(MODEL, warranty_period=365, warranty_labor_period=90)
		make_model(PLAIN)
		if not frappe.db.exists("Customer", OTHER):
			frappe.get_doc({"doctype": "Customer", "customer_name": OTHER}).insert()
		if not frappe.db.exists("Customer", DEALER):
			frappe.get_doc(
				{"doctype": "Customer", "customer_name": DEALER, "customer_group": dealers.dealer_group()}
			).insert()
		cls.bought = add_days(nowdate(), -10)

	def register(self, serial_no, item_code=MODEL, customer=CUSTOMER, **values):
		with as_user(REP):
			return registration.register_serial(customer, serial_no, item_code, self.bought, **values)

	def test_a_serial_is_the_customers_with_the_coverage_the_model_gives_from_the_day_bought(self):
		registered = self.register("SR-NEW-1")
		unit = frappe.get_doc("Serial No", "SR-NEW-1")
		assert (unit.item_code, unit.customer, unit.company) == (MODEL, CUSTOMER, COMPANY)
		answer = coverage.resolve("SR-NEW-1")
		assert str(answer.parts_covered_until) == add_days(self.bought, 365)
		assert str(answer.labor_covered_until) == add_days(self.bought, 90)
		assert frappe.db.get_value("Warranty Coverage", registered["coverage"], "source_name") == "SR-NEW-1"
		assert registered["line"].startswith("Parts covered until")

	def make_receipt(self, name):
		receipt = frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": b"receipt", "is_private": 1}
		).insert(ignore_permissions=True)
		return receipt

	def test_a_proof_of_purchase_is_kept_on_the_coverage(self):
		receipt = self.make_receipt("sr-receipt-1.txt")
		registered = self.register("SR-PROOF-1", proof_of_purchase=receipt.file_url)
		kept = frappe.db.get_value(
			"File",
			receipt.name,
			["attached_to_doctype", "attached_to_name", "document_type", "is_private"],
			as_dict=True,
		)
		assert (kept.attached_to_doctype, kept.attached_to_name) == (
			"Warranty Coverage",
			registered["coverage"],
		)
		assert (kept.document_type, kept.is_private) == ("Proof of purchase", 1)

	def test_a_proof_of_purchase_of_a_model_with_no_coverage_is_kept_on_the_serial(self):
		receipt = self.make_receipt("sr-receipt-2.txt")
		self.register("SR-PROOF-2", item_code=PLAIN, proof_of_purchase=receipt.file_url)
		kept = frappe.db.get_value(
			"File", receipt.name, ["attached_to_doctype", "attached_to_name"], as_dict=True
		)
		assert (kept.attached_to_doctype, kept.attached_to_name) == ("Serial No", "SR-PROOF-2")

	def test_a_public_file_is_refused_as_a_proof_of_purchase(self):
		receipt = frappe.get_doc(
			{"doctype": "File", "file_name": "sr-receipt-3.txt", "content": b"receipt", "is_private": 0}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-PROOF-3", proof_of_purchase=receipt.file_url)
		assert not frappe.db.exists("Serial No", "SR-PROOF-3")

	def test_the_preview_says_what_the_registration_then_says(self):
		with as_user(REP):
			previewed = registration.preview(MODEL, self.bought, "SR-NEW-2")
		registered = self.register("SR-NEW-2")
		assert previewed["line"] == registered["line"]
		assert previewed["parts_covered_until"] == add_days(self.bought, 365)

	def test_a_serial_that_exists_gives_its_item_and_a_new_one_gives_none(self):
		frappe.get_doc(
			{"doctype": "Serial No", "serial_no": "SR-LOOSE-2", "item_code": MODEL, "company": COMPANY}
		).insert()
		with as_user(REP):
			assert registration.item_of_serial("SR-LOOSE-2") == MODEL
			assert registration.item_of_serial("SR-NEVER-SEEN") is None

	def test_a_user_who_may_not_make_serials_is_not_told_the_item(self):
		with as_user("Guest"), self.assertRaises(frappe.PermissionError):
			registration.item_of_serial("SR-LOOSE-2")

	def test_a_model_that_gives_no_coverage_is_registered_with_no_coverage(self):
		registered = self.register("SR-PLAIN-1", item_code=PLAIN)
		assert registered["coverage"] is None
		assert registered["line"] == "Parts not covered. Labor not covered."
		assert frappe.db.get_value("Serial No", "SR-PLAIN-1", "customer") == CUSTOMER

	def test_a_serial_that_exists_with_no_owner_is_taken_over(self):
		frappe.get_doc(
			{"doctype": "Serial No", "serial_no": "SR-LOOSE-1", "item_code": MODEL, "company": COMPANY}
		).insert()
		self.register("SR-LOOSE-1")
		assert frappe.db.get_value("Serial No", "SR-LOOSE-1", "customer") == CUSTOMER
		assert coverage.resolve("SR-LOOSE-1").parts_covered

	def test_a_serial_a_dealer_owns_is_taken_over_and_the_dealer_stays_as_sold_through(self):
		frappe.get_doc(
			{
				"doctype": "Serial No",
				"serial_no": "SR-DEALER-1",
				"item_code": MODEL,
				"company": COMPANY,
				"customer": DEALER,
			}
		).insert()
		self.register("SR-DEALER-1")
		unit = frappe.get_doc("Serial No", "SR-DEALER-1")
		assert (unit.customer, unit.dealer) == (CUSTOMER, DEALER)
		assert coverage.resolve("SR-DEALER-1").parts_covered

	def test_the_preview_of_a_serial_that_exists_says_who_sold_it_and_warns_of_a_day_before_it_shipped(self):
		shipped = add_days(self.bought, 5)
		frappe.get_doc(
			{
				"doctype": "Serial No",
				"serial_no": "SR-DEALER-2",
				"item_code": MODEL,
				"company": COMPANY,
				"dealer": DEALER,
				"shipped_on": shipped,
			}
		).insert()
		with as_user(REP):
			early = registration.preview(MODEL, self.bought, "SR-DEALER-2")
			late = registration.preview(MODEL, shipped, "SR-DEALER-2")
			new = registration.preview(MODEL, self.bought, "SR-NEVER-SEEN")
		assert (early["sold_through"], early["shipped_on"]) == (DEALER, shipped)
		assert early["warning"]
		assert late["warning"] is None
		assert (new["sold_through"], new["shipped_on"], new["warning"]) == (None, None, None)

	def test_a_serial_still_in_the_companys_stock_is_refused(self):
		warehouse = frappe.db.get_value("Warehouse", {"company": COMPANY, "is_group": 0}, "name")
		serial = frappe.get_doc(
			{
				"doctype": "Serial No",
				"serial_no": "SR-STOCK-1",
				"item_code": MODEL,
				"company": COMPANY,
				"warehouse": warehouse,
			}
		)
		# ERPNext refuses a new Serial No with a warehouse unless the stock ledger makes it.
		serial.via_stock_ledger = True
		serial.insert()
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-STOCK-1")
		assert not frappe.db.get_value("Serial No", "SR-STOCK-1", "customer")
		assert not frappe.db.exists("Warranty Coverage", {"serial_no": "SR-STOCK-1"})

	def test_a_serial_of_another_customer_the_wrong_model_and_a_second_registration_are_refused(self):
		self.register("SR-TAKEN-1")
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-TAKEN-1", customer=OTHER)
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-TAKEN-1", item_code=PLAIN)
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-TAKEN-1")

	def test_a_missing_serial_and_a_missing_customer_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.register("  ")
		with self.assertRaises(frappe.DoesNotExistError):
			self.register("SR-NEW-3", customer="Nobody At All")

	def test_a_value_for_a_field_that_is_not_in_the_dialog_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.register("SR-NEW-4", extra={"status": "Delivered"})
		assert not frappe.db.exists("Serial No", "SR-NEW-4")

	def test_a_user_who_may_not_make_serials_is_refused(self):
		with as_user("Guest"), self.assertRaises(frappe.PermissionError):
			registration.register_serial(CUSTOMER, "SR-NEW-5", MODEL, self.bought)
