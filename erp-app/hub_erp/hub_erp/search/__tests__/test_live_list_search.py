# License: MIT
"""Checks of the one search box of a list (`list_search.py`) on a real ERP site with MariaDB: its one read of Global Search
(with the time cap MariaDB runs), the step inward through a child table of Dynamic Links that the field lists give, and the
cap of 500 rows.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.search.__tests__.test_live_list_search

The tables roll back at the end; Global Search is a MyISAM table, so its rows are deleted by hand.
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
from frappe.utils import global_search

from hub_erp.search import list_search
from hub_erp.search.__tests__.test_live_engine import insert, sync_global_search

MARK = "ZQLIST"


class TestListSearchLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		turned_on = list_search.get_doctypes_for_global_search()
		if not {"Customer", "Contact"} <= set(turned_on):
			self.skipTest(
				f"Global Search Settings of this site do not turn on Customer and Contact: {turned_on}"
			)

	@classmethod
	def tearDownClass(cls):
		frappe.db.sql("delete from `__global_search` where name like %s", f"{MARK}%")
		super().tearDownClass()

	def test_a_customer_is_found_by_its_words_and_through_the_links_table_of_its_contact(self):
		insert(
			"Customer",
			[
				{"name": f"{MARK}-C-1", "customer_name": "Zqlist Whitfield"},
				{"name": f"{MARK}-C-2", "customer_name": "Pat Kim"},
			],
		)
		sync_global_search("Customer", [f"{MARK}-C-1"], "Customer Name : Zqlist Whitfield")
		insert("Contact", [{"name": f"{MARK}-Morgan", "first_name": "Zqmorgan"}])
		insert(
			"Dynamic Link",
			[
				{
					"name": f"{MARK}-L-1",
					"parent": f"{MARK}-Morgan",
					"parenttype": "Contact",
					"parentfield": "links",
					"link_doctype": "Customer",
					"link_name": f"{MARK}-C-2",
				}
			],
		)
		sync_global_search("Contact", [f"{MARK}-Morgan"], "First Name : Zqmorgan")

		self.assertEqual(
			list_search.find("Customer", "zqlist whit"),
			{
				"names": [f"{MARK}-C-1"],
				"why": {f"{MARK}-C-1": [{"value": "Zqlist Whitfield"}]},
				"too_many": False,
			},
		)
		self.assertEqual(
			list_search.find("Customer", "zqmorgan"),
			{
				"names": [f"{MARK}-C-2"],
				"why": {f"{MARK}-C-2": [{"doctype": "Contact", "name": f"{MARK}-Morgan"}]},
				"too_many": False,
			},
		)

	def test_a_phone_number_typed_as_chatwoot_sends_it_finds_the_customer_of_the_saved_contact_that_holds_it(
		self,
	):
		customer = frappe.get_doc(
			{"doctype": "Customer", "customer_name": f"{MARK} Phone Customer", "customer_type": "Company"}
		).insert()
		holder = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"{MARK} Phone",
				"phone_nos": [{"phone": "(415) 555-0987", "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer.name}],
			}
		).insert()
		global_search.sync_global_search()

		for typed in ("+14155550987", "(415) 555-0987", "4155550987"):
			answer = list_search.find("Customer", typed)
			self.assertIn(customer.name, answer["names"], typed)
			self.assertEqual(
				answer["why"][customer.name], [{"doctype": "Contact", "name": holder.name}], typed
			)

	def test_a_word_in_more_than_500_global_search_rows_stops_at_500_and_says_there_are_too_many(self):
		names = [f"{MARK}-M-{number:03}" for number in range(600)]
		insert("Customer", [{"name": name, "customer_name": f"Zqmany {name[-3:]}"} for name in names])
		sync_global_search("Customer", names, "Customer Name : Zqmany")

		answer = list_search.find("Customer", "zqmany")

		self.assertTrue(answer["too_many"])
		self.assertEqual(len(answer["names"]), list_search.MOST_FOUND)
