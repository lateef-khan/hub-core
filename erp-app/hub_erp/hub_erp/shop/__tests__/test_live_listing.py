# License: MIT
"""Checks of the shop's product list (`listing.py`) on a real ERP site with Webshop: its pages are Webshop's own.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_listing

Each check runs Webshop's listing call twice on the same parts, once with Webshop's own `ProductQuery` and once with
`listing.wrap`'s, and the answers must be equal; the counts and the "in stock" marks are also worked out by hand. A
page holds 2 parts. The checks run as a visitor who is not signed in, as most shoppers are, except the wishlist's, which
signs in a new shopper (Webshop makes the shopper's Customer, as on a sign-up). The parts of the Item Group "LST Parts",
by ranking:

    LST-1   stock item, warehouse All Warehouses - TC (a group), 5 in Stores - TC under it, price 10   in stock
    LST-2   stock item, warehouse All Warehouses - TC, no stock, price 20                             not in stock
    LST-3   stock item, warehouse Stores - TC, 2 there, price 30                                       in stock
    LST-4   not a stock item, no warehouse, price 40                                                   in stock
    LST-5   stock item on back order, warehouse All Warehouses - TC, 1 in Stores - TC, no price      not in stock
    LST-6   stock item, no warehouse, no price                                                         not in stock
    LST-7   in the group "LST Other", listed in "LST Parts" by a Website Item Group row               not in stock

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
from webshop.webshop import api
from webshop.webshop.doctype.wishlist.wishlist import add_to_wishlist
from webshop.webshop.product_data_engine.query import ProductQuery

from hub_erp.shop import listing
from hub_erp.shop.guest import visitor_party

PRICE_LIST = "Standard Selling"
SHOPPER = "lst-shopper@example.com"
COMPANY = "Test Company"
SHELF = "Stores - TC"
TOP = "All Warehouses - TC"
GROUP = "LST Parts"
OTHER = "LST Other"
IN_STOCK = {
	"LST-1": True,
	"LST-2": False,
	"LST-3": True,
	"LST-4": True,
	"LST-5": False,
	"LST-6": False,
	"LST-7": False,
}


def make_group(name):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": "All Item Groups"}
		).insert()


def make_part(code, ranking, warehouse=None, stock_item=1, price=None, group=GROUP, **website_fields):
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": group,
			"stock_uom": "Nos",
			"is_stock_item": stock_item,
		}
	).insert()
	if price is not None:
		frappe.get_doc(
			{"doctype": "Item Price", "item_code": code, "price_list": PRICE_LIST, "price_list_rate": price}
		).insert()
	frappe.get_doc(
		{
			"doctype": "Website Item",
			"item_code": code,
			"web_item_name": code,
			"published": 1,
			"ranking": ranking,
			"website_warehouse": warehouse,
			**website_fields,
		}
	).insert()


def receive(code, qty):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"items": [{"item_code": code, "t_warehouse": SHELF, "qty": qty, "basic_rate": 1}],
		}
	).insert().submit()


def listing_page(engine, **args):
	"""Webshop's listing call, with its `ProductQuery` made by `engine`. Not its `settings`: each call reads its own copy
	of Webshop Settings."""
	query_args = {"field_filters": {}, "attribute_filters": {}, "item_group": GROUP, "start": 0, **args}
	with mock.patch.object(api, "ProductQuery", engine):
		answer = api.get_product_filter_data(query_args)
	return {key: value for key, value in answer.items() if key != "settings"}


class TestListingLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		visitor_party.install()
		cls.shop_query = listing.wrap(ProductQuery)

	def setUp(self):
		frappe.db.savepoint("listing")
		frappe.set_user("Administrator")
		for field, value in {
			"enabled": 1,
			"enable_checkout": 0,
			"company": COMPANY,
			"price_list": PRICE_LIST,
			# Webshop makes a Customer of this group for a signed-in user with none.
			"default_customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
			"show_price": 1,
			"hide_price_for_guest": 0,
			"show_stock_availability": 1,
			"products_per_page": 2,
			"hide_variants": 0,
		}.items():
			frappe.db.set_single_value("Webshop Settings", field, value)
		make_group(GROUP)
		make_group(OTHER)
		make_part("LST-1", 70, TOP, price=10)
		make_part("LST-2", 60, TOP, price=20)
		make_part("LST-3", 50, SHELF, price=30)
		make_part("LST-4", 40, stock_item=0, price=40)
		make_part("LST-5", 30, TOP, on_backorder=1)
		make_part("LST-6", 20)
		make_part("LST-7", 10, TOP, group=OTHER, website_item_groups=[{"item_group": GROUP}])
		receive("LST-1", 5)
		receive("LST-3", 2)
		receive("LST-5", 1)
		frappe.set_user("Guest")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="listing")

	def assert_same_as_webshop(self, **args):
		"""The page with the shop's query, after checking it is Webshop's own."""
		ours = listing_page(self.shop_query, **args)
		self.assertEqual(ours, listing_page(ProductQuery, **args))
		return ours

	def test_every_page_of_the_group_is_webshops_own_with_its_count_from_the_page_on(self):
		for start, codes, count in (
			(0, ["LST-1", "LST-2"], 7),
			(2, ["LST-3", "LST-4"], 5),
			(4, ["LST-5", "LST-6"], 3),
			(6, ["LST-7"], 1),
		):
			with self.subTest(start=start):
				page = self.assert_same_as_webshop(start=start)
				self.assertEqual([item.item_code for item in page["items"]], codes)
				self.assertEqual(page["items_count"], count)
				self.assertEqual(
					{item.item_code: item.in_stock for item in page["items"]},
					{code: IN_STOCK[code] for code in codes},
				)

	def test_a_visitor_who_is_not_signed_in_sees_webshops_prices(self):
		page = self.assert_same_as_webshop()

		self.assertEqual([item.price_list_rate for item in page["items"]], [10, 20])

	def test_a_search_and_a_field_filter_are_webshops_own(self):
		self.assertEqual(self.assert_same_as_webshop(item_group=None, search="LST-")["items_count"], 7)
		page = self.assert_same_as_webshop(item_group=None, field_filters={"item_code": ["LST-3", "LST-6"]})
		self.assertEqual(page["items_count"], 2)

	def test_the_prices_and_wishlist_of_a_signed_in_shopper_are_webshops_own(self):
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User", "email": SHOPPER, "first_name": "LST Shopper", "send_welcome_email": 0}
		).insert()
		frappe.set_user(SHOPPER)
		add_to_wishlist("LST-2")

		page = self.assert_same_as_webshop()

		self.assertEqual([item.wished for item in page["items"]], [False, True])
		self.assertEqual([item.price_list_rate for item in page["items"]], [10, 20])
