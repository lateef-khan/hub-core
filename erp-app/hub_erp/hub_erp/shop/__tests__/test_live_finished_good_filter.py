# License: MIT
"""Checks of the shop's finished good filter on a real ERPNext site, with numbers worked out by hand.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_finished_good_filter

The finished goods and parts:

    Sole      Treadmills   MF-F63  holds MF-BELT, MF-DECK, MF-NUT, and MF-NUT on a second line
    Sole      Treadmills   MF-F80  holds MF-BELT, MF-MOTOR
    Sole      Ellipticals  MF-E25  holds MF-NUT
    Spirit    Treadmills   MF-XT   holds MF-MOTOR
    Spirit    Treadmills   MF-OLD  holds MF-DECK, but the Item is disabled (a finished good that is no longer sold)
    (none)    Treadmills   MF-NEW  holds MF-NUT, with an older BOM that holds MF-DECK, no longer the default

Everything the tests make is rolled back at the end.
"""

import unittest
from typing import ClassVar
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests import IntegrationTestCase

from hub_erp.shop import finished_good_filter as module
from hub_erp.shop.in_tree import InTree


class Setup:
	label = "Find parts for your finished good"
	levels = ("brand", "item_group")
	filters: ClassVar[dict] = {"disabled": 0}


class SoleOnly(Setup):
	"""A list in the filters: only the finished goods of these brands (here, one) are in the tree."""

	filters: ClassVar[dict] = {"disabled": 0, "brand": ["Sole"]}


class SoleAndSpirit(Setup):
	filters: ClassVar[dict] = {"disabled": 0, "brand": ["Sole", "Spirit"]}


class FinishedGoodsTree(Setup):
	"""Item Group says what a finished good is: the group MF Finished goods and every group under it."""

	levels = ("item_group",)
	filters: ClassVar[dict] = {"disabled": 0, "item_group": InTree("MF Finished Goods")}


COMPANY = "Test Company"
BELT, DECK, MOTOR, NUT = "MF-BELT", "MF-DECK", "MF-MOTOR", "MF-NUT"
FINISHED_GOODS = {
	# code: (brand, group, parts)
	"MF-F63": ("Sole", "MF Treadmills", [BELT, DECK, NUT, NUT]),
	"MF-F80": ("Sole", "MF Treadmills", [BELT, MOTOR]),
	"MF-E25": ("Sole", "MF Ellipticals", [NUT]),
	"MF-XT": ("Spirit", "MF Treadmills", [MOTOR]),
	"MF-OLD": ("Spirit", "MF Treadmills", [DECK]),
	"MF-NEW": ("", "MF Treadmills", [NUT]),
}


class OnlyTheseFinishedGoods(Setup):
	"""The filters of Setup, with the Items limited to the ones this file makes: a site can hold other finished goods."""

	filters: ClassVar[dict] = {"disabled": 0, "item_code": list(FINISHED_GOODS)}


def make_group(name, parent="All Item Groups"):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": parent}
		).insert()


def make_item(code, group, brand=None):
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": group,
			"brand": brand or None,
			"stock_uom": "Nos",
			"is_stock_item": 0,
		}
	).insert()


def make_bom(finished_good, parts, default=True):
	bom = frappe.get_doc(
		{
			"doctype": "BOM",
			"item": finished_good,
			"company": COMPANY,
			"quantity": 1,
			"is_default": 1 if default else 0,
			"items": [{"item_code": part, "qty": 1, "rate": 1} for part in parts],
		}
	).insert()
	bom.submit()
	return bom


def publish(code):
	frappe.get_doc(
		{
			"doctype": "Website Item",
			"item_code": code,
			"web_item_name": code,
			"item_group": "All Item Groups",
			"published": 1,
		}
	).insert()


class TestFinishedGoodFilterLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		for group in ("MF Treadmills", "MF Ellipticals", "MF Parts"):
			make_group(group)
		for brand in ("Sole", "Spirit"):
			if not frappe.db.exists("Brand", brand):
				frappe.get_doc({"doctype": "Brand", "brand": brand}).insert()
		for part in (BELT, DECK, MOTOR, NUT):
			make_item(part, "MF Parts")
			publish(part)
		for code, (brand, group, parts) in FINISHED_GOODS.items():
			make_item(code, group, brand)
			if code == "MF-NEW":
				make_bom(code, [DECK], default=False)
				make_bom(code, parts)
			else:
				make_bom(code, parts)
		# ERPNext refuses a BOM on a disabled Item, so the finished good is disabled after its BOM is made.
		frappe.db.set_value("Item", "MF-OLD", "disabled", 1)

	def setUp(self):
		patcher = mock.patch.object(module, "finished_good_setup", return_value=Setup)
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_the_top_of_the_tree_counts_the_current_finished_goods_of_each_brand(self):
		with mock.patch.object(module, "finished_good_setup", return_value=OnlyTheseFinishedGoods):
			answer = module.get_finished_good_nodes()
		counts = {node["value"]: node["count"] for node in answer["nodes"]}
		# MF-OLD is disabled, so Spirit has one; MF-NEW has no brand and is listed as "".
		self.assertEqual(counts, {"Sole": 3, "Spirit": 1, "": 1})

	def test_a_brand_lists_its_finished_good_types_and_a_type_its_finished_goods(self):
		types = module.get_finished_good_nodes('["Sole"]')
		self.assertEqual(
			{node["value"]: node["count"] for node in types["nodes"]},
			{"MF Treadmills": 2, "MF Ellipticals": 1},
		)
		finished_goods = module.get_finished_good_nodes('["Sole", "MF Treadmills"]')
		self.assertEqual([node["value"] for node in finished_goods["nodes"]], ["MF-F63", "MF-F80"])
		self.assertEqual(finished_goods["nodes"][0]["group"], "Sole > MF Treadmills")

	def test_a_find_looks_in_every_brand_and_type_and_takes_percent_as_a_letter(self):
		found = module.get_finished_good_nodes(None, query="mf-f")
		self.assertEqual([node["value"] for node in found["nodes"]], ["MF-F63", "MF-F80"])
		self.assertEqual(module.get_finished_good_nodes(None, query="%")["nodes"], [])

	def test_the_parts_of_a_finished_good_are_the_lines_of_its_default_bom(self):
		self.assertEqual(sorted(module.parts_fitting(Setup, ["MF-F63"])), [BELT, DECK, NUT])
		# MF-NEW's older BOM holds the deck; only its default BOM counts.
		self.assertEqual(module.parts_fitting(Setup, ["MF-NEW"]), [NUT])

	def test_the_parts_of_two_finished_goods_are_listed_once(self):
		self.assertEqual(sorted(module.parts_fitting(Setup, ["MF-F63", "MF-F80"])), [BELT, DECK, MOTOR, NUT])

	def test_the_finished_goods_a_part_fits_are_the_current_ones_only(self):
		answer = module.get_finished_goods_for_part(DECK)
		# MF-F63 only: MF-OLD is disabled and MF-NEW's BOM with the deck is not the default.
		self.assertEqual((answer["total"], [node["value"] for node in answer["nodes"]]), (1, ["MF-F63"]))
		nut = module.get_finished_goods_for_part(NUT)
		# MF-F63 holds the nut on two lines and counts once.
		self.assertEqual(
			(nut["total"], sorted(node["value"] for node in nut["nodes"])),
			(3, ["MF-E25", "MF-F63", "MF-NEW"]),
		)

	def test_a_part_that_is_not_published_fits_nothing(self):
		frappe.db.set_value("Website Item", {"item_code": NUT}, "published", 0)
		self.addCleanup(frappe.db.set_value, "Website Item", {"item_code": NUT}, "published", 1)
		self.assertEqual(module.get_finished_goods_for_part(NUT)["total"], 0)

	def test_the_chips_name_the_current_finished_goods_that_were_asked_for(self):
		names = module.get_finished_good_names('["MF-F63", "MF-OLD", "NO-SUCH"]')
		self.assertEqual([(row["value"], row["label"]) for row in names], [("MF-F63", "MF-F63")])

	def test_scope_makes_a_filter_that_webshops_listing_call_accepts(self):
		from hub_erp.shop.search import get_product_filter_data

		result = get_product_filter_data({"field_filters": {"finished_good": ["MF-F63"]}})
		self.assertEqual(sorted(item["item_code"] for item in result["items"]), [BELT, DECK, NUT])
		self.assertEqual(result["total_count"], 3)

		both = get_product_filter_data({"field_filters": {"finished_good": ["MF-F63", "MF-XT"]}})
		self.assertEqual(sorted(item["item_code"] for item in both["items"]), [BELT, DECK, MOTOR, NUT])

		inside = get_product_filter_data({"field_filters": {"finished_good": ["MF-F63"]}, "search": "BELT"})
		self.assertEqual([item["item_code"] for item in inside["items"]], [BELT])

		nothing = get_product_filter_data({"field_filters": {"finished_good": ["NO-SUCH"]}})
		self.assertEqual(nothing["items"], [])

	def test_a_list_in_the_filters_keeps_only_the_finished_goods_with_one_of_the_values(self):
		with mock.patch.object(module, "finished_good_setup", return_value=SoleAndSpirit):
			counts = {node["value"]: node["count"] for node in module.get_finished_good_nodes()["nodes"]}
		# MF-OLD is disabled; MF-NEW has no brand, so it is not in the list.
		self.assertEqual(counts, {"Sole": 3, "Spirit": 1})

	def test_a_brand_outside_the_list_is_not_in_the_tree(self):
		with mock.patch.object(module, "finished_good_setup", return_value=SoleOnly):
			self.assertEqual(
				[(node["value"], node["count"]) for node in module.get_finished_good_nodes()["nodes"]],
				[("Sole", 3)],
			)
			spirit = module.get_finished_good_nodes('["Spirit", "MF Treadmills"]')
			self.assertEqual(spirit["nodes"], [])
			self.assertEqual(module.get_finished_good_nodes(None, query="MF-XT")["nodes"], [])

	def test_the_finished_goods_of_a_brand_outside_the_list_have_no_part_in_a_pick(self):
		with mock.patch.object(module, "finished_good_setup", return_value=SoleOnly):
			# MF-XT (Spirit) holds only the motor; MF-F80 (Sole) holds the belt and the motor.
			self.assertEqual(module.parts_fitting(SoleOnly, ["MF-XT"]), [])
			self.assertEqual(sorted(module.parts_fitting(SoleOnly, ["MF-F80", "MF-XT"])), [BELT, MOTOR])
			self.assertEqual(
				module.scope({"field_filters": {"finished_good": ["MF-XT"]}})["field_filters"],
				{"item_code": [module.NO_PART]},
			)
			motor = module.get_finished_goods_for_part(MOTOR)
		self.assertEqual((motor["total"], [node["value"] for node in motor["nodes"]]), (1, ["MF-F80"]))
		self.assertEqual(module.get_finished_goods_for_part(MOTOR)["total"], 2)

	def test_a_finished_good_outside_the_filters_in_the_address_lists_no_part(self):
		from hub_erp.shop.search import get_product_filter_data

		with mock.patch.object(module, "finished_good_setup", return_value=SoleOnly):
			result = get_product_filter_data({"field_filters": {"finished_good": ["MF-XT"]}})
		self.assertEqual(result["items"], [])

	def test_a_group_filter_takes_the_group_and_every_group_under_it_and_a_bom_alone_is_no_finished_good(
		self,
	):
		# Made in a savepoint: the finished goods above must keep their counts in the other tests.
		frappe.db.savepoint("mf_tree")
		self.addCleanup(frappe.db.rollback, save_point="mf_tree")
		make_group("MF Finished Goods")
		make_group("MF Mach Treadmills", "MF Finished Goods")
		make_group("MF Mach Deep", "MF Mach Treadmills")
		# MF-T1 sits one group under MF Finished Goods, MF-T2 two groups under it. MF-SUB is a sub-assembly: it has a BOM
		# and sits in MF Parts, outside the tree.
		for code, group in (
			("MF-T1", "MF Mach Treadmills"),
			("MF-T2", "MF Mach Deep"),
			("MF-SUB", "MF Parts"),
		):
			make_item(code, group)
			make_bom(code, [NUT])

		with mock.patch.object(module, "finished_good_setup", return_value=FinishedGoodsTree):
			tree = module.get_finished_good_nodes()
			self.assertEqual(
				{node["value"]: node["count"] for node in tree["nodes"]},
				{"MF Mach Treadmills": 1, "MF Mach Deep": 1},
			)
			self.assertEqual(module.parts_fitting(FinishedGoodsTree, ["MF-T2"]), [NUT])
			# The sub-assembly and the finished goods of the other groups are outside the tree.
			self.assertEqual(module.parts_fitting(FinishedGoodsTree, ["MF-SUB", "MF-F63"]), [])

		class DeepOnly(Setup):
			filters: ClassVar[dict] = {"item_group": InTree("MF Mach Deep")}

		self.assertEqual(sorted(module.finished_goods_in_scope(DeepOnly, ["MF-T1", "MF-T2"])), ["MF-T2"])

		class ParentOnly(Setup):
			filters: ClassVar[dict] = {"item_group": "MF Finished Goods"}

		# A plain value is only that group: no Item sits directly in MF Finished Goods.
		self.assertEqual(module.finished_goods_in_scope(ParentOnly, ["MF-T1", "MF-T2"]), {})

		class NoGroupFilter(Setup):
			filters: ClassVar[dict] = {"disabled": 0}

		# With no group filter the sub-assembly is a finished good too: a BOM alone does not say what a finished good is.
		self.assertIn("MF-SUB", module.finished_goods_in_scope(NoGroupFilter, ["MF-SUB"]))
