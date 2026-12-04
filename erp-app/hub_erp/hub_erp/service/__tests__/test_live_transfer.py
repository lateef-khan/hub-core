# License: MIT
"""Checks of a second owner on a real ERP site: a unit moved to a new owner with its warranty, and a warranty voided.
They run as a person with the roles of a person who takes the call (see ROLES in test_live_send_items.py).

They need a bench, so they are skipped where the framework is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_transfer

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

from hub_erp.service import coverage, registration, transfer
from hub_erp.service.__tests__.test_live_claims import CUSTOMER, as_user, make_masters
from hub_erp.service.__tests__.test_live_registration import MODEL, OTHER, make_model
from hub_erp.service.__tests__.test_live_send_items import REP, make_rep


class TestTransferLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		make_rep()
		make_model(MODEL, warranty_period=365)
		if not frappe.db.exists("Customer", OTHER):
			frappe.get_doc({"doctype": "Customer", "customer_name": OTHER}).insert()
		cls.bought = add_days(nowdate(), -10)

	def registered(self, serial_no):
		with as_user(REP):
			registration.register_serial(CUSTOMER, serial_no, MODEL, self.bought)

	def test_the_warranty_goes_with_the_unit_and_keeps_its_dates(self):
		self.registered("SR-MOVE-1")
		before = coverage.resolve("SR-MOVE-1")
		with as_user(REP):
			moved = transfer.transfer_unit("SR-MOVE-1", OTHER, "Sold on")
		assert frappe.db.get_value("Serial No", "SR-MOVE-1", "customer") == OTHER
		after = coverage.resolve("SR-MOVE-1")
		assert after.components == before.components
		assert before.components[0].covered_until is not None
		assert frappe.db.get_value("Warranty Coverage", moved["coverages"][0], "customer") == OTHER
		old = frappe.db.get_value("Warranty Coverage", before.coverages[0], ["docstatus", "void_reason"])
		assert old == (2, f"Transferred to {OTHER}: Sold on")

	def test_a_transfer_with_no_reason_or_to_the_same_owner_is_refused(self):
		self.registered("SR-MOVE-2")
		with as_user(REP):
			with self.assertRaises(frappe.ValidationError):
				transfer.transfer_unit("SR-MOVE-2", OTHER, " ")
			with self.assertRaises(frappe.ValidationError):
				transfer.transfer_unit("SR-MOVE-2", CUSTOMER, "Sold on")

	def test_a_voided_warranty_is_gone_and_the_unit_keeps_its_owner(self):
		self.registered("SR-VOID-1")
		with as_user(REP):
			transfer.void_warranty("SR-VOID-1", "Bought used")
		assert not coverage.resolve("SR-VOID-1").any_covered
		assert frappe.db.get_value("Serial No", "SR-VOID-1", "customer") == CUSTOMER

	def test_a_unit_with_a_voided_warranty_moves_without_one(self):
		self.registered("SR-VOID-2")
		with as_user(REP):
			transfer.void_warranty("SR-VOID-2", "Bought used")
			moved = transfer.transfer_unit("SR-VOID-2", OTHER, "Sold on")
		assert moved["coverages"] == []
		assert frappe.db.get_value("Serial No", "SR-VOID-2", "customer") == OTHER
		assert not coverage.resolve("SR-VOID-2").any_covered
