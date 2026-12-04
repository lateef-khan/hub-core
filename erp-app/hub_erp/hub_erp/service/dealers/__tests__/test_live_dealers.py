# License: MIT
"""Checks of a delivery to a dealer on a real ERP site: it makes no coverage and writes "Sold Through" and
"Shipped On" on the unit, and cancelling the delivery, returning it, and cancelling the return keep the unit true.

They need a bench, so they are skipped where the framework is not installed. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.dealers.__tests__.test_live_dealers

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

from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_return
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, nowdate

from hub_erp.service.__tests__.test_live_installed_base import deliver, make_masters, receive
from hub_erp.service.dealers import settings

# A name no real dealer has: MariaDB names are case-blind, so a plain name could reuse a real Customer.
DEALER = "ZZ Hub ERP Test Dealer"
# A site may give the dealer group subgroups, so the test dealer sits in a leaf group under the dealer group.
LEAF_GROUP = "ZZ Hub ERP Test Dealers"


def make_dealer(name=DEALER):
	"""A Customer in a leaf Customer Group under the dealer group."""
	if not frappe.db.exists("Customer Group", LEAF_GROUP):
		frappe.get_doc(
			{
				"doctype": "Customer Group",
				"customer_group_name": LEAF_GROUP,
				"parent_customer_group": settings.dealer_group(),
			}
		).insert()
	if not frappe.db.exists("Customer", name):
		frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_group": LEAF_GROUP}).insert()


def facts(serial_no):
	return frappe.db.get_value("Serial No", serial_no, ["dealer", "shipped_on"], as_dict=True)


class TestDealerDeliveryLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		make_dealer()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_delivery_to_a_dealer_makes_no_coverage_and_names_the_dealer_and_the_ship_day(self):
		receive(["DL-A1"])
		deliver(["DL-A1"], customer=DEALER)
		self.assertEqual(facts("DL-A1"), {"dealer": DEALER, "shipped_on": getdate(nowdate())})
		self.assertFalse(frappe.db.exists("Warranty Coverage", {"serial_no": "DL-A1"}))

	def test_cancelling_a_delivery_to_a_dealer_clears_them(self):
		receive(["DL-B1"])
		delivery = deliver(["DL-B1"], customer=DEALER)
		delivery.cancel()
		self.assertEqual(facts("DL-B1"), {"dealer": None, "shipped_on": None})

	def test_a_return_from_a_dealer_clears_them_and_cancelling_the_return_writes_them_again(self):
		receive(["DL-C1"])
		delivery = deliver(["DL-C1"], customer=DEALER)
		returned = make_sales_return(delivery.name)
		returned.insert()
		returned.submit()
		self.assertEqual(facts("DL-C1"), {"dealer": None, "shipped_on": None})
		returned.cancel()
		self.assertEqual(facts("DL-C1"), {"dealer": DEALER, "shipped_on": getdate(nowdate())})
