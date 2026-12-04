# License: MIT
"""Checks of the catalog rule on a real ERP site with Webshop, with the answers worked out by hand.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.__tests__.test_live_catalog_rule

A row of the settings may also carry an item filter and a BOM filter. The tests of those use Brands of their own, and
machines with a BOM, and the answers are the parts and machines counted by hand in each test.

Every test uses Item Groups of its own, so the counts of "Publish now" are the test's alone. Everything the tests make is
rolled back at the end.
"""

import json
import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase

from hub_erp.shop import catalog_rule
from hub_erp.shop.catalog_rule import Counts

PRICE_LIST = "Standard Selling"
SETTINGS = "Shop Catalog Settings"
COMPANY = "Test Company"
SHELF = "Stores - TC"
TOP = "All Warehouses - TC"  # a group warehouse: Webshop reads the stock of the shelves under it


def make_group(name, parent="All Item Groups"):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": parent}
		).insert()
	return name


def make_brand(name):
	if not frappe.db.exists("Brand", name):
		frappe.get_doc({"doctype": "Brand", "brand": name}).insert()
	return name


def brand_filter(*brands):
	return json.dumps([["Item", "brand", "in", list(brands)]])


def make_bom(machine, parts, default=True):
	bom = frappe.get_doc(
		{
			"doctype": "BOM",
			"item": machine,
			"company": COMPANY,
			"quantity": 1,
			"is_default": 1 if default else 0,
			"items": [{"item_code": part, "qty": 1, "rate": 1} for part in parts],
		}
	).insert()
	bom.submit()
	return bom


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


def set_rule(groups, priced=False, warehouse=""):
	"""One row with these Item Groups and no filter, or no row for no group."""
	set_rows([{"item_groups": "\n".join(groups)}] if groups else [], priced, warehouse)


def set_rows(rows, priced=False, warehouse=""):
	settings = frappe.get_doc(SETTINGS)
	settings.set("rows", rows)
	settings.only_items_with_a_price = int(priced)
	settings.website_warehouse = warehouse
	settings.save()


def website_item(code):
	"""(published, marked) of the Item's Website Item, or None."""
	row = frappe.db.get_value(
		"Website Item", {"item_code": code}, ["published", catalog_rule.MARK], as_dict=True
	)
	return (row.published, row[catalog_rule.MARK]) if row else None


def receive(code, qty, warehouse=SHELF):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"items": [{"item_code": code, "t_warehouse": warehouse, "qty": qty, "basic_rate": 1}],
		}
	).insert().submit()


def shown_in_stock(code):
	"""What the product page reads: Webshop's stock read for the Item's Website Item."""
	from webshop.webshop.utils.product import get_web_item_qty_in_stock

	return get_web_item_qty_in_stock(code, "website_warehouse").in_stock


def website_warehouse(code):
	return frappe.db.get_value("Website Item", {"item_code": code}, "website_warehouse")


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
		settings.set("rows", [{"item_groups": f"{group}\n{group}"}])
		with self.assertRaises(frappe.ValidationError):
			settings.save()

		settings.set("rows", [{"item_groups": group}])
		settings.only_items_with_a_price = 1
		frappe.db.set_single_value("Webshop Settings", "price_list", None)
		try:
			with self.assertRaises(frappe.ValidationError):
				settings.save()
		finally:
			frappe.db.set_single_value("Webshop Settings", "price_list", PRICE_LIST)

	def test_the_settings_refuse_an_unknown_group_a_row_with_nothing_and_filters_item_cannot_use(self):
		group = make_group("CRG-M Parts")
		for row in (
			{"item_groups": f"{group}\nCRG-M No Such Group"},
			{"title": "empty"},
			{"item_groups": group, "item_filters": json.dumps([["Item", "no_such_field", "=", 1]])},
			{"item_groups": group, "parent_filters": json.dumps([["Item", "brand", "is not like", "x"]])},
			{"item_groups": group, "parent_filters": json.dumps([["Customer", "customer_name", "=", "x"]])},
			{"item_groups": group, "item_filters": "not a list"},
		):
			with self.subTest(row=row), self.assertRaises(frappe.ValidationError):
				set_rows([row])

	def test_a_bad_filter_is_told_once_with_its_row(self):
		group = make_group("CRG-O Parts")
		frappe.clear_messages()
		with self.assertRaises(frappe.ValidationError):
			set_rows(
				[{"item_groups": group, "parent_filters": json.dumps([["Item", "no_such_field", "=", 1]])}]
			)

		self.assertEqual(
			[message["message"] for message in frappe.local.message_log],
			["Row 1: Item has no field no_such_field."],
		)

	def test_the_settings_keep_the_groups_and_the_filters_in_one_form(self):
		group = make_group("CRG-N Parts")
		make_brand("CRG-N Spirit")
		# The picker sends a fifth part, "hidden", and the groups may have blank lines.
		picked = json.dumps([["Item", "brand", "=", "CRG-N Spirit", False]])
		set_rows([{"item_groups": f"\n {group} \n", "parent_filters": picked}])

		row = frappe.get_doc(SETTINGS).rows[0]

		self.assertEqual(row.item_groups, group)
		self.assertEqual(json.loads(row.parent_filters), [["Item", "brand", "=", "CRG-N Spirit"]])
		self.assertFalse(row.item_filters)

	def _machines_and_parts(self, key):
		"""Spirit and Xterra machines and a Sole one, each with a BOM, and parts counted by hand:

		P1 on the Spirit BOM, P2 on the Xterra BOM, P3 on the Sole BOM only, P4 on no BOM,
		P5 on the Spirit BOM but in another Item Group, P6 on a Spirit BOM that is not the default.
		"""
		parts_group = make_group(f"CRP-{key} Parts")
		other_group = make_group(f"CRP-{key} Other")
		machine_group = make_group(f"CRP-{key} Machines")
		spirit, xterra, sole = (make_brand(f"CRP-{key} {name}") for name in ("Spirit", "Xterra", "Sole"))
		p = {number: f"CRP-{key}-P{number}" for number in range(1, 7)}
		for number, code in p.items():
			make_item(code, other_group if number == 5 else parts_group)
		machines = {
			"spirit": (f"CRP-{key}-MS", spirit, [p[1], p[5]]),
			"xterra": (f"CRP-{key}-MX", xterra, [p[2]]),
			"sole": (f"CRP-{key}-MO", sole, [p[3]]),
		}
		for code, brand, parts in machines.values():
			make_item(code, machine_group, brand=brand)
			make_bom(code, parts)
		make_bom(machines["spirit"][0], [p[6]], default=False)
		return {
			"parts_group": parts_group,
			"machine_group": machine_group,
			"spirit": spirit,
			"xterra": xterra,
			"sole": sole,
			"parts": p,
			"machines": {name: values[0] for name, values in machines.items()},
		}

	def test_a_row_lists_only_the_items_on_the_bom_of_the_items_that_match_its_filter(self):
		made = self._machines_and_parts("A")
		p = made["parts"]
		set_rows(
			[
				{
					"item_groups": made["parts_group"],
					"parent_filters": brand_filter(made["spirit"], made["xterra"]),
				}
			]
		)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=2, unpublished=0))

		self.assertEqual(website_item(p[1]), (1, 1), "on the Spirit BOM")
		self.assertEqual(website_item(p[2]), (1, 1), "on the Xterra BOM")
		self.assertIsNone(website_item(p[3]), "on the Sole BOM only")
		self.assertIsNone(website_item(p[4]), "on no BOM")
		self.assertIsNone(website_item(p[5]), "on a Spirit BOM, but not in the row's group")
		self.assertIsNone(website_item(p[6]), "on a BOM that is not the default")
		for machine in made["machines"].values():
			self.assertIsNone(website_item(machine), "a machine is not a part")
		self.assertEqual(catalog_rule.publish_all(), Counts(), "a second run changes nothing")

	def test_a_parent_that_changes_brand_takes_its_parts_out_on_publish_now_and_a_part_follows_on_its_save(
		self,
	):
		made = self._machines_and_parts("B")
		p, machine = made["parts"], made["machines"]["spirit"]
		set_rows([{"item_groups": made["parts_group"], "parent_filters": brand_filter(made["spirit"])}])
		self.assertEqual(catalog_rule.publish_all(), Counts(published=1))
		self.assertEqual(website_item(p[1]), (1, 1))

		frappe.db.set_value("Item", machine, "brand", made["sole"])
		item = frappe.get_doc("Item", p[1])
		item.save()
		self.assertEqual(website_item(p[1]), (0, 1), "the part's save takes it back out, the record stays")

		frappe.db.set_value("Item", machine, "brand", made["spirit"])
		self.assertEqual(catalog_rule.publish_all(), Counts(published=1), "and Publish now lists it again")
		self.assertEqual(website_item(p[1]), (1, 1))

	def test_a_part_added_to_a_matching_bom_is_listed_on_its_next_save(self):
		made = self._machines_and_parts("C")
		set_rows([{"item_groups": made["parts_group"], "parent_filters": brand_filter(made["xterra"])}])
		catalog_rule.publish_all()
		late = make_item("CRP-C-LATE", made["parts_group"])
		self.assertIsNone(website_item("CRP-C-LATE"))

		make_bom(made["machines"]["xterra"], [made["parts"][2], "CRP-C-LATE"])
		late.description = "now on the BOM"
		late.save()

		self.assertEqual(website_item("CRP-C-LATE"), (1, 1))

	def test_an_item_is_listed_when_any_row_takes_it(self):
		made = self._machines_and_parts("D")
		p, machines = made["parts"], made["machines"]
		set_rows(
			[
				{
					"title": "Parts",
					"item_groups": made["parts_group"],
					"parent_filters": brand_filter(made["spirit"], made["xterra"]),
				},
				{
					"title": "Machines",
					"item_groups": made["machine_group"],
					"item_filters": json.dumps(
						[
							["Item", "brand", "in", [made["spirit"], made["xterra"]]],
							["Item", "disabled", "=", 0],
						]
					),
				},
			]
		)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=4))

		self.assertEqual(website_item(p[1]), (1, 1))
		self.assertEqual(website_item(p[2]), (1, 1))
		self.assertEqual(website_item(machines["spirit"]), (1, 1))
		self.assertEqual(website_item(machines["xterra"]), (1, 1))
		self.assertIsNone(website_item(machines["sole"]), "a Sole machine fails the machines row")
		self.assertIsNone(website_item(p[3]), "and its part fails the parts row")

	def test_a_row_with_only_a_filter_takes_the_matching_items_of_every_group(self):
		made = self._machines_and_parts("E")
		set_rows([{"item_filters": brand_filter(made["sole"])}])

		self.assertEqual(catalog_rule.publish_all(), Counts(published=1))

		self.assertEqual(website_item(made["machines"]["sole"]), (1, 1))

	def test_the_price_check_applies_to_every_row(self):
		made = self._machines_and_parts("F")
		p = made["parts"]
		make_price(p[1], 3)
		set_rows(
			[
				{
					"item_groups": made["parts_group"],
					"parent_filters": brand_filter(made["spirit"], made["xterra"]),
				}
			],
			priced=True,
		)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=1))

		self.assertEqual(website_item(p[1]), (1, 1))
		self.assertIsNone(website_item(p[2]), "on a matching BOM, but with no price")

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

		# The framework also sends doc_update and list_update events for each Website Item saved: only the msgprint counts.
		messages = [call for call in publish_realtime.call_args_list if call.args[:1] == ("msgprint",)]
		self.assertEqual(
			messages,
			[
				mock.call(
					"msgprint",
					{
						"message": "Catalog published. 2 published, 0 unpublished, 0 warehouse set.",
						"indicator": "green",
						"title": "Publish now",
					},
					user=frappe.session.user,
				)
			],
		)

	def test_a_part_the_rule_makes_shows_in_stock_with_the_website_warehouse(self):
		group = make_group("CRG-L Parts")
		make_item("CRG-L-1", group, is_stock_item=1)
		receive("CRG-L-1", 5)
		set_rule([group])
		catalog_rule.publish_all()
		self.assertFalse(website_warehouse("CRG-L-1"), "no warehouse in the settings: none set, as before")
		self.assertEqual(shown_in_stock("CRG-L-1"), 0, "so it reads out of stock")

		# A group out of the rule for now: saved into the rule's group, the Item would be published on save.
		new = make_group("CRG-L New")
		make_item("CRG-L-2", new, is_stock_item=1)
		receive("CRG-L-2", 5)
		set_rule([group, new], warehouse=SHELF)

		self.assertEqual(catalog_rule.publish_all(), Counts(published=1, warehoused=1))

		self.assertEqual(website_warehouse("CRG-L-2"), SHELF, "made with the warehouse")
		self.assertEqual(shown_in_stock("CRG-L-2"), 1)
		self.assertEqual(website_warehouse("CRG-L-1"), SHELF, "marked, had none: filled")
		self.assertEqual(shown_in_stock("CRG-L-1"), 1)

	def test_a_group_warehouse_shows_the_stock_of_its_shelves(self):
		group = make_group("CRG-M Parts")
		make_item("CRG-M-1", group, is_stock_item=1)
		make_item("CRG-M-2", group, is_stock_item=1)
		receive("CRG-M-1", 3)
		set_rule([group], warehouse=TOP)

		catalog_rule.publish_all()

		self.assertEqual(website_warehouse("CRG-M-1"), TOP)
		self.assertEqual(shown_in_stock("CRG-M-1"), 1)
		self.assertEqual(shown_in_stock("CRG-M-2"), 0, "no stock on hand")

	def test_a_part_saved_into_the_rule_gets_the_warehouse_on_save(self):
		group = make_group("CRG-N Parts")
		set_rule([group], warehouse=SHELF)

		make_item("CRG-N-1", group)

		self.assertEqual(website_item("CRG-N-1"), (1, 1))
		self.assertEqual(website_warehouse("CRG-N-1"), SHELF)

	def test_the_rule_keeps_a_warehouse_that_is_there_and_leaves_a_persons_website_item_alone(self):
		group = make_group("CRG-O Parts")
		set_rule([group])
		made = make_item("CRG-O-1", group)
		frappe.db.set_value("Website Item", {"item_code": made.item_code}, "website_warehouse", TOP)
		person = make_item("CRG-O-2", make_group("CRG-O Other"))
		frappe.get_doc(
			{"doctype": "Website Item", "item_code": person.item_code, "web_item_name": person.item_code}
		).insert()
		set_rule([group, "CRG-O Other"], warehouse=SHELF)

		catalog_rule.publish_all()

		self.assertEqual(website_warehouse("CRG-O-1"), TOP, "a warehouse that is there stays")
		self.assertFalse(website_warehouse("CRG-O-2"), "a person's Website Item stays as it is")
