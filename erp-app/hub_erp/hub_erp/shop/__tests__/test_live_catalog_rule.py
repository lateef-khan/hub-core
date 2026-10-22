# License: MIT
"""Checks of the catalog rule on a real ERPNext site with Webshop, with the answers worked out by hand.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_catalog_rule

Every test uses Item Groups of its own, so the counts of "Publish now" are the test's alone. Everything the tests make is
rolled back at the end.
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

from hub_erp.shop import catalog_rule
from hub_erp.shop.catalog_rule import Counts

PRICE_LIST = "Standard Selling"
SETTINGS = "Shop Catalog Settings"


def make_group(name, parent="All Item Groups"):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": parent}
		).insert()
	return name


def make_item(code, group, **fields):
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": group,
			"stock_uom": "Nos",
			"is_stock_item": 0,
			**fields,
		}
	).insert()


def make_price(code, rate, price_list=PRICE_LIST, **fields):
	return frappe.get_doc(
		{
			"doctype": "Item Price",
			"item_code": code,
			"price_list": price_list,
			"price_list_rate": rate,
			**fields,
		}
	).insert()


def set_rule(groups, priced=False):
	settings = frappe.get_doc(SETTINGS)
	settings.set("item_groups", [{"item_group": group} for group in groups])
	settings.only_items_with_a_price = int(priced)
	settings.save()


def website_item(code):
	"""(published, marked) of the Item's Website Item, or None."""
	row = frappe.db.get_value(
		"Website Item", {"item_code": code}, ["published", catalog_rule.MARK], as_dict=True
	)
	return (row.published, row[catalog_rule.MARK]) if row else None


class TestCatalogRuleLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Webshop Settings", "price_list", PRICE_LIST)
		set_rule([])

	def setUp(self):
		frappe.db.savepoint("catalog_rule")
		set_rule([])

	def tearDown(self):
		frappe.db.rollback(save_point="catalog_rule")

	def test_publish_now_lists_the_items_of_the_group_and_its_subgroups_and_no_others(self):
		top = make_group("CRG-A Parts")
		belts = make_group("CRG-A Belts", top)
		other = make_group("CRG-A Other")
		make_item("CRG-A-1", top)
		make_item("CRG-A-2", belts)
		make_item("CRG-A-3", other)
		make_item("CRG-A-4", belts, disabled=1)
		set_rule([top])

		self.assertEqual(catalog_rule.publish_all(), Counts(published=2, unpublished=0))

		self.assertEqual(website_item("CRG-A-1"), (1, 1))
		self.assertEqual(website_item("CRG-A-2"), (1, 1))
		self.assertIsNone(website_item("CRG-A-3"))
		self.assertIsNone(website_item("CRG-A-4"))
		self.assertEqual(catalog_rule.publish_all(), Counts(), "a second run changes nothing")

	def test_an_item_saved_into_the_group_is_published_and_one_moved_out_is_unpublished_not_deleted(self):
		group = make_group("CRG-B Parts")
		outside = make_group("CRG-B Other")
		set_rule([group])

		item = make_item("CRG-B-1", group)
		self.assertEqual(website_item("CRG-B-1"), (1, 1))

		item.item_group = outside
		item.save()
		self.assertEqual(website_item("CRG-B-1"), (0, 1), "unpublished, and the record is still there")

		item.item_group = group
		item.save()
		self.assertEqual(website_item("CRG-B-1"), (1, 1))

	def test_a_website_item_that_a_person_made_is_never_changed(self):
		group = make_group("CRG-C Parts")
		outside = make_group("CRG-C Other")
		inside = make_item("CRG-C-1", group)
		stray = make_item("CRG-C-2", outside)
		for item in (inside, stray):
			frappe.get_doc(
				{
					"doctype": "Website Item",
					"item_code": item.item_code,
					"web_item_name": item.item_code,
					"published": 0 if item is inside else 1,
				}
			).insert()
		set_rule([group])

		self.assertEqual(catalog_rule.publish_all(), Counts(published=0, unpublished=0))

		self.assertEqual(website_item("CRG-C-1"), (0, 0), "in the rule, hidden by a person: stays hidden")
		self.assertEqual(website_item("CRG-C-2"), (1, 0), "out of the rule, made by a person: stays listed")

	def test_untick_the_mark_to_take_a_website_item_over(self):
		group = make_group("CRG-D Parts")
		outside = make_group("CRG-D Other")
		set_rule([group])
		item = make_item("CRG-D-1", group)
		frappe.db.set_value("Website Item", {"item_code": "CRG-D-1"}, catalog_rule.MARK, 0)

		item.item_group = outside
		item.save()

		self.assertEqual(website_item("CRG-D-1"), (1, 0))

	def test_only_items_with_a_price_in_the_shop_price_list(self):
		group = make_group("CRG-E Parts")
		make_item("CRG-E-1", group)
		make_item("CRG-E-2", group)
		make_item("CRG-E-3", group)
		make_item("CRG-E-4", group)
		make_price("CRG-E-1", 12.5)
		make_price("CRG-E-2", 0)
		make_price("CRG-E-3", 9, price_list="Standard Buying")
		set_rule([group], priced=True)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=1))

		self.assertEqual(website_item("CRG-E-1"), (1, 1))
		for code in ("CRG-E-2", "CRG-E-3", "CRG-E-4"):
			self.assertIsNone(website_item(code))

	def test_only_a_price_valid_today_counts(self):
		group = make_group("CRG-L Parts")
		today = frappe.utils.getdate()
		for code in ("CRG-L-1", "CRG-L-2", "CRG-L-3"):
			make_item(code, group)
		make_price("CRG-L-1", 5, valid_from=frappe.utils.add_days(today, -30), valid_upto=today)
		make_price(
			"CRG-L-2",
			5,
			valid_from=frappe.utils.add_days(today, -30),
			valid_upto=frappe.utils.add_days(today, -1),
		)
		make_price("CRG-L-3", 5, valid_from=frappe.utils.add_days(today, 1))
		set_rule([group], priced=True)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=1))

		self.assertEqual(website_item("CRG-L-1"), (1, 1), "valid up to today")
		self.assertIsNone(website_item("CRG-L-2"), "expired yesterday")
		self.assertIsNone(website_item("CRG-L-3"), "valid from tomorrow")

	def test_a_new_price_publishes_the_item_and_a_deleted_price_unpublishes_it(self):
		group = make_group("CRG-F Parts")
		make_item("CRG-F-1", group)
		set_rule([group], priced=True)
		self.assertIsNone(website_item("CRG-F-1"))

		price = make_price("CRG-F-1", 4)
		self.assertEqual(website_item("CRG-F-1"), (1, 1))

		price.price_list_rate = 0
		price.save()
		self.assertEqual(website_item("CRG-F-1"), (0, 1))

		price.price_list_rate = 6
		price.save()
		self.assertEqual(website_item("CRG-F-1"), (1, 1))

		frappe.delete_doc("Item Price", price.name)
		self.assertEqual(website_item("CRG-F-1"), (0, 1))

	def test_a_price_in_another_price_list_changes_nothing(self):
		group = make_group("CRG-G Parts")
		make_item("CRG-G-1", group)
		set_rule([group], priced=True)

		make_price("CRG-G-1", 4, price_list="Standard Buying")

		self.assertIsNone(website_item("CRG-G-1"))

	def test_a_disabled_item_is_unpublished_and_stays_so_when_enabled_again_out_of_the_rule(self):
		group = make_group("CRG-H Parts")
		outside = make_group("CRG-H Other")
		set_rule([group])
		item = make_item("CRG-H-1", group)
		self.assertEqual(website_item("CRG-H-1"), (1, 1))

		item.disabled = 1
		item.save()
		self.assertEqual(website_item("CRG-H-1"), (0, 1))

		item.item_group = outside
		item.save()
		item.disabled = 0
		item.save()
		self.assertEqual(
			website_item("CRG-H-1"), (0, 1), "Webshop publishes it again on enable; the rule takes it back"
		)

	def test_an_empty_list_turns_the_rule_off(self):
		group = make_group("CRG-I Parts")
		make_item("CRG-I-1", group)

		self.assertEqual(catalog_rule.publish_all(), Counts())
		make_item("CRG-I-2", group)

		self.assertIsNone(website_item("CRG-I-1"))
		self.assertIsNone(website_item("CRG-I-2"))

	def test_the_settings_refuse_a_group_twice_and_a_price_rule_without_a_price_list(self):
		group = make_group("CRG-J Parts")
		settings = frappe.get_doc(SETTINGS)
		settings.set("item_groups", [{"item_group": group}, {"item_group": group}])
		with self.assertRaises(frappe.ValidationError):
			settings.save()

		settings.set("item_groups", [{"item_group": group}])
		settings.only_items_with_a_price = 1
		frappe.db.set_single_value("Webshop Settings", "price_list", None)
		try:
			with self.assertRaises(frappe.ValidationError):
				settings.save()
		finally:
			frappe.db.set_single_value("Webshop Settings", "price_list", PRICE_LIST)

	def test_the_job_sends_its_counts_to_the_user(self):
		group = make_group("CRG-K Parts")
		make_item("CRG-K-1", group)
		make_item("CRG-K-2", group)
		set_rule([group])

		with (
			mock.patch.object(frappe.db, "commit"),  # a commit would end the test's savepoint
			mock.patch.object(frappe, "publish_realtime") as publish_realtime,
		):
			catalog_rule.publish_and_tell()

		# Frappe also sends doc_update and list_update events for each Website Item saved: only the msgprint counts.
		messages = [call for call in publish_realtime.call_args_list if call.args[:1] == ("msgprint",)]
		self.assertEqual(
			messages,
			[
				mock.call(
					"msgprint",
					{
						"message": "Catalog published. 2 published, 0 unpublished.",
						"indicator": "green",
						"title": "Publish now",
					},
					user=frappe.session.user,
				)
			],
		)
