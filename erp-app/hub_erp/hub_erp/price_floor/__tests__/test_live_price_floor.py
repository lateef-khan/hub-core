# License: MIT
"""Checks of the price floor on a real ERPNext site: a Pricing Rule with a Floor Price List and a Sales Order or Quotation
line, with ERPNext matching the rules and reading the price lists.

The prices are worked by hand. The item sells at 100.00 on the retail list and 70.00 on the dealer list, and a discount rule
takes 10 percent off, so the line is 90.00 unless a person types another price. A line at 70.00 is on the floor and may
be saved; 60.00 is below it.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe mocked).
On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.price_floor.__tests__.test_live_price_floor

Everything the tests make is rolled back at the end.
"""

import json
import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from erpnext.controllers.accounts_controller import update_child_qty_rate
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.price_floor import list_price, matching
from hub_erp.price_floor.custom_fields import apply_custom_fields

COMPANY = "Test Company"
CUSTOMER = "PF Customer"
BOLT = "PF-BOLT"  # 100.00 retail, 70.00 dealer, in Nos; a Box is 10 Nos
NUT = "PF-NUT"  # 5.00 retail, no dealer price
RETAIL = "PF Retail"
DEALER = "PF Dealer"
EURO_DEALER = "PF Dealer EUR"  # 35.00 EUR for a bolt; a Euro is worth 2.00 US dollars
SALES_USER = "pf-sales@example.com"
MANAGER = "pf-manager@example.com"
OVERRIDE_ROLE = "Sales Manager"


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def make(doctype, **values):
	return frappe.get_doc({"doctype": doctype, **values}).insert()


def make_item(code, uoms=()):
	if not frappe.db.exists("Item", code):
		make(
			"Item",
			item_code=code,
			item_group="All Item Groups",
			stock_uom="Nos",
			is_stock_item=0,
			uoms=[{"uom": "Nos", "conversion_factor": 1}, *uoms],
		)


def make_price_list(name, currency="USD"):
	if not frappe.db.exists("Price List", name):
		make("Price List", price_list_name=name, currency=currency, selling=1, enabled=1)


def make_price(item_code, price_list, rate):
	make("Item Price", item_code=item_code, price_list=price_list, price_list_rate=rate, selling=1)


def make_user(email, *roles):
	if not frappe.db.exists("User", email):
		make(
			"User",
			email=email,
			first_name=email.split("@")[0],
			send_welcome_email=0,
			roles=[{"role": role} for role in ("Sales User", *roles)],
		)


def make_rule(title, discount=0, floor=None, block=1, validate_applied=1, multiple=0, priority=0, **values):
	"""A Pricing Rule on the bolt: `floor` makes it a floor rule, which keeps the price; `discount` percent makes it a discount rule."""
	return make(
		"Pricing Rule",
		title=title,
		apply_on="Item Code",
		items=[{"item_code": BOLT}],
		selling=1,
		company=COMPANY,
		price_or_product_discount="Price",
		rate_or_discount="Discount Percentage",
		discount_percentage=discount,
		validate_applied_rule=validate_applied,
		floor_price_list=floor,
		block_below_floor=block,
		apply_multiple_pricing_rules=multiple,
		priority=priority,
		**values,
	)


def order(doctype="Sales Order", rate=None, item_code=BOLT, uom="Nos", **values):
	"""An order of one unit. A typed `rate` reaches ERPNext as the Desk form sends it: the discount that makes the price
	list rate (100.00 a Nos, 1000.00 a Box) into the rate typed."""
	doc = frappe.new_doc(doctype)
	line = {"item_code": item_code, "qty": 1, "uom": uom}
	if rate is not None:
		line["price_list_rate"] = {BOLT: 100, NUT: 5}[item_code] * (10 if uom == "Box" else 1)
		line["discount_amount"] = line["price_list_rate"] - rate
	doc.update(
		{
			"company": COMPANY,
			"selling_price_list": RETAIL,
			"currency": "USD",
			**(
				{"customer": CUSTOMER, "delivery_date": add_days(nowdate(), 7)}
				if doctype == "Sales Order"
				else {"quotation_to": "Customer", "party_name": CUSTOMER}
			),
			**values,
		}
	)
	doc.append("items", line)
	return doc


class TestPriceFloorLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		apply_custom_fields()
		if not frappe.db.exists("Customer", CUSTOMER):
			make("Customer", customer_name=CUSTOMER)
		make_item(BOLT, uoms=[{"uom": "Box", "conversion_factor": 10}])
		make_item(NUT)
		for name in (RETAIL, DEALER):
			make_price_list(name)
		make_price_list(EURO_DEALER, "EUR")
		make_price(BOLT, RETAIL, 100)
		make_price(BOLT, DEALER, 70)
		make_price(BOLT, EURO_DEALER, 35)
		make_price(NUT, RETAIL, 5)
		make(
			"Currency Exchange",
			date=nowdate(),
			from_currency="EUR",
			to_currency="USD",
			exchange_rate=2.0,
			for_selling=1,
		)
		make_user(SALES_USER)
		make_user(MANAGER, OVERRIDE_ROLE)

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("price_floor")
		frappe.db.set_single_value("Selling Settings", "price_floor_override_role", "")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="price_floor")

	def saved_rate(self, doc):
		doc.insert()
		return doc.items[0].net_rate

	def test_a_typed_price_below_the_dealer_price_is_refused_and_the_dealer_price_is_allowed(self):
		make_rule("floor", floor=DEALER)
		with self.assertRaises(frappe.ValidationError) as refused:
			order(rate=60).insert()
		message = str(refused.exception)
		self.assertIn("Row 1", message)
		self.assertIn("60.00", message)
		self.assertIn("70.00", message)
		self.assertIn(DEALER, message)
		self.assertEqual(self.saved_rate(order(rate=70)), 70)
		self.assertEqual(self.saved_rate(order(rate=95)), 95)

	def test_erpnext_records_only_the_discount_rule_that_wins_on_priority_and_the_floor_rule_is_still_found(
		self,
	):
		floor = make_rule("floor", floor=DEALER)
		make_rule("ten percent off", discount=10, validate_applied=0, priority=2)
		doc = order()
		doc.insert()
		self.assertEqual(doc.items[0].rate, 90)
		self.assertEqual(len(json.loads(doc.items[0].pricing_rules)), 1)
		self.assertEqual([rule["name"] for rule in matching.floor_rules(doc, doc.items[0])], [floor.name])

	def test_the_floor_holds_when_a_discount_rule_that_wins_on_priority_takes_the_price_below_it(self):
		make_rule("floor", floor=DEALER)
		make_rule("forty percent off", discount=40, validate_applied=0, priority=2)
		with self.assertRaises(frappe.ValidationError) as refused:
			order().insert()
		self.assertIn("60.00", str(refused.exception))

	def test_the_floor_holds_when_the_floor_rule_is_the_one_erpnext_applies(self):
		make_rule("floor", floor=DEALER, priority=2)
		make_rule("ten percent off", discount=10, validate_applied=0, priority=1)
		with self.assertRaises(frappe.ValidationError):
			order(rate=60).insert()

	def test_the_floor_holds_when_every_rule_applies_together(self):
		floor = make_rule("floor", floor=DEALER, multiple=1)
		make_rule("ten percent off", discount=10, validate_applied=0, multiple=1)
		doc = order()
		doc.insert()
		self.assertEqual(len(json.loads(doc.items[0].pricing_rules)), 2)
		self.assertEqual([rule["name"] for rule in matching.floor_rules(doc, doc.items[0])], [floor.name])
		make_rule("forty percent off", discount=40, validate_applied=0, multiple=1, priority=2)
		with self.assertRaises(frappe.ValidationError):
			order().insert()

	def test_a_discount_that_takes_the_price_below_the_floor_is_refused_too(self):
		make_rule("floor", floor=DEALER)
		with self.assertRaises(frappe.ValidationError):
			order(rate=100, additional_discount_percentage=40).insert()

	def test_ticking_ignore_pricing_rule_does_not_lift_the_floor(self):
		make_rule("floor", floor=DEALER)
		with self.assertRaises(frappe.ValidationError):
			order(rate=60, ignore_pricing_rule=1).insert()

	def test_a_quotation_is_held_to_the_floor_too(self):
		make_rule("floor", floor=DEALER)
		with self.assertRaises(frappe.ValidationError):
			order("Quotation", rate=60).insert()
		self.assertEqual(self.saved_rate(order("Quotation", rate=70)), 70)

	def test_update_items_on_a_submitted_order_cannot_take_a_line_below_the_floor(self):
		make_rule("floor", floor=DEALER)
		doc = order(rate=70)
		doc.insert()
		doc.submit()
		row = doc.items[0]
		with self.assertRaises(frappe.ValidationError):
			update_child_qty_rate(
				"Sales Order",
				json.dumps([{"docname": row.name, "item_code": BOLT, "qty": 1, "rate": 60}]),
				doc.name,
			)
		update_child_qty_rate(
			"Sales Order",
			json.dumps([{"docname": row.name, "item_code": BOLT, "qty": 2, "rate": 75}]),
			doc.name,
		)
		self.assertEqual(frappe.db.get_value("Sales Order Item", row.name, "rate"), 75)

	def test_a_rule_that_does_not_block_warns_and_lets_the_save_through(self):
		make_rule("floor", floor=DEALER, block=0)
		frappe.clear_messages()
		self.assertEqual(self.saved_rate(order(rate=60)), 60)
		self.assertIn("Row 1", str(frappe.message_log))

	def test_the_override_role_may_save_below_the_floor_and_others_may_not(self):
		make_rule("floor", floor=DEALER)
		frappe.db.set_single_value("Selling Settings", "price_floor_override_role", OVERRIDE_ROLE)
		with as_user(SALES_USER), self.assertRaises(frappe.ValidationError):
			order(rate=60).insert()
		with as_user(MANAGER):
			self.assertEqual(self.saved_rate(order(rate=60)), 60)

	def test_with_no_override_role_nobody_may_go_below_the_floor(self):
		make_rule("floor", floor=DEALER)
		with as_user(MANAGER), self.assertRaises(frappe.ValidationError):
			order(rate=60).insert()

	def test_a_box_is_held_to_ten_times_the_dealer_price_of_one(self):
		make_rule("floor", floor=DEALER)
		with self.assertRaises(frappe.ValidationError) as refused:
			order(rate=650, uom="Box").insert()
		self.assertIn("700.00", str(refused.exception))
		self.assertEqual(self.saved_rate(order(rate=700, uom="Box")), 700)

	def test_a_floor_list_in_another_currency_is_converted_to_the_orders(self):
		make_rule("floor", floor=EURO_DEALER)
		with self.assertRaises(frappe.ValidationError) as refused:
			order(rate=60).insert()
		self.assertIn("70.00", str(refused.exception))
		self.assertEqual(self.saved_rate(order(rate=70)), 70)

	def test_an_item_with_no_price_on_the_floor_list_has_no_floor(self):
		make_rule("floor", floor=DEALER)
		self.assertEqual(self.saved_rate(order(item_code=NUT, rate=1)), 1)

	def test_a_rule_that_does_not_match_the_line_gives_no_floor(self):
		make_rule("floor", floor=DEALER, applicable_for="Customer", customer=CUSTOMER)
		make("Customer", customer_name="PF Other Customer")
		self.assertEqual(self.saved_rate(order(rate=60, customer="PF Other Customer")), 60)

	def test_a_rule_with_a_floor_must_leave_the_price_alone(self):
		with self.assertRaises(frappe.ValidationError):
			make_rule("floor", floor=DEALER, validate_applied=0)

	def test_floor_rules_are_found_only_when_one_is_in_use(self):
		frappe.db.set_value("Pricing Rule", {"floor_price_list": ["is", "set"]}, "disable", 1)
		self.assertFalse(matching.has_floor_rules())
		make_rule("floor", floor=DEALER)
		self.assertTrue(matching.has_floor_rules())

	def test_quick_price_gives_the_price_of_the_picked_list_for_the_lines_unit(self):
		doc = order()
		doc.items[0].uom = "Box"
		doc.items[0].conversion_factor = 10
		doc.items[0].name = "pf-line"
		self.assertEqual(list_price.line_price(json.dumps(doc.as_dict()), "pf-line", DEALER), 700)
		doc.items[0].uom = "Nos"
		doc.items[0].conversion_factor = 1
		self.assertEqual(list_price.line_price(json.dumps(doc.as_dict()), "pf-line", DEALER), 70)
		self.assertEqual(list_price.line_price(json.dumps(doc.as_dict()), "pf-line", EURO_DEALER), 70)

	def test_quick_price_gives_nothing_for_an_item_a_list_has_no_price_for(self):
		doc = order(item_code=NUT)
		doc.items[0].name = "pf-line"
		self.assertIsNone(list_price.line_price(json.dumps(doc.as_dict()), "pf-line", DEALER))
