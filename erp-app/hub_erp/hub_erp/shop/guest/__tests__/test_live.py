# License: MIT
"""Checks of guest checkout on a real ERP site with Webshop, with the answers worked out by hand.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.shop.guest.__tests__.test_live

Everything the tests make is rolled back at the end, except what the sign-in link commits, which the test of it
stops. The payment is not here: it is Webshop's and `shop/payment.py`'s, and has no gateway on a bare site.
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
from webshop.webshop.doctype.website_item.website_item import make_website_item
from webshop.webshop.shopping_cart.cart import update_cart

from hub_erp.shop.guest import checkout, claim, cleanup, details, settings, shopper

COMPANY = "Test Company"
ITEM = "GC-LIVE-PART"
PRICE = 25
DEALER_PRICE = 10
SHIPPING = {
	"line1": "12 Oak Street",
	"city": "Austin",
	"state": "TX",
	"pincode": "78701",
	"country": "United States",
}


def form(email, **changes):
	return json.dumps(
		{
			"email": email,
			"full_name": "Ann Lee",
			"phone": "512-555-0100",
			"shipping": SHIPPING,
			"billing_same": 1,
			**changes,
		}
	)


def make_shop():
	"""Webshop on, the price list with the part at 25, the guest Customer Group, and a dealer whose own price
	list has it at 10. Safe to run again."""
	if not frappe.db.exists("Customer Group", "Guests"):
		frappe.get_doc(
			{
				"doctype": "Customer Group",
				"customer_group_name": "Guests",
				"parent_customer_group": "All Customer Groups",
			}
		).insert()
	if not frappe.db.exists("Price List", "Dealer"):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": "Dealer",
				"currency": "USD",
				"selling": 1,
				"enabled": 1,
			}
		).insert()
	if not frappe.db.exists("Item", ITEM):
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_name": ITEM,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert()
		for price_list, rate in (("Standard Selling", PRICE), ("Dealer", DEALER_PRICE)):
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": ITEM,
					"price_list": price_list,
					"price_list_rate": rate,
					"currency": "USD",
					"selling": 1,
				}
			).insert()
		web = make_website_item(item, save=False)
		web.published = 1
		web.insert()
	if not frappe.db.exists("Customer", "GC Dealer"):
		dealer = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "GC Dealer",
				"customer_type": "Company",
				"customer_group": "Commercial",
				"territory": "All Territories",
				"default_price_list": "Dealer",
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "User",
				"email": "gc.dealer@example.com",
				"first_name": "Dee",
				"user_type": "Website User",
				"send_welcome_email": 0,
				"roles": [{"role": "Customer"}],
			}
		).insert(ignore_permissions=True)
		dealer.append("portal_users", {"user": "gc.dealer@example.com"})
		dealer.save()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Dee",
				"email_ids": [{"email_id": "gc.dealer@example.com", "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": "GC Dealer"}],
			}
		).insert(ignore_permissions=True)
	shop = frappe.get_single("Webshop Settings")
	shop.enabled = 1
	shop.enable_checkout = 0
	shop.company = COMPANY
	shop.price_list = "Standard Selling"
	shop.default_customer_group = "Individual"
	shop.allow_items_not_in_stock = 1
	shop.hub_erp_guest_checkout = 1
	shop.hub_erp_guest_customer_group = "Guests"
	shop.save()


def shop_as_a_guest_shopper(email, qty=2):
	"""A new shopper with `qty` of the part in the cart. Leaves the session as that shopper."""
	user = shopper.make_shopper()
	frappe.set_user(user)
	update_cart(ITEM, qty)
	details.save_details(form(email))
	return user


class TestGuestCheckoutLive(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		make_shop()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_a_guests_order_is_on_the_shoppers_own_customer_in_the_guest_group_at_the_guest_price(self):
		user = shop_as_a_guest_shopper("Ann.Lee@Example.com")

		with mock.patch("frappe.sendmail") as sendmail:
			order = frappe.get_doc("Sales Order", checkout.place_order())

		customer = shopper.shopper_customer(user)
		self.assertEqual(order.customer, customer)
		self.assertEqual(frappe.db.get_value("Customer", customer, "customer_group"), "Guests")
		self.assertEqual(
			frappe.db.get_value("Customer", customer, "hub_erp_guest_email"), "ann.lee@example.com"
		)
		self.assertEqual(order.contact_email, "ann.lee@example.com")
		self.assertEqual(order.grand_total, 2 * PRICE)
		self.assertEqual(order.docstatus, 1)
		self.assertEqual(sendmail.call_args.kwargs["recipients"], ["ann.lee@example.com"])
		self.assertEqual(sendmail.call_args.kwargs["args"]["order"], order.name)
		self.assertTrue(frappe.db.exists("User", "ann.lee@example.com"))
		self.assertTrue(frappe.has_website_permission(order, "read", user))

	def test_a_stranger_who_types_a_dealers_email_gets_neither_the_dealers_price_nor_the_dealers_account(
		self,
	):
		portal_before = frappe.get_all("Portal User", filters={"parent": "GC Dealer"}, pluck="user")
		contacts_before = frappe.get_all(
			"Contact Email", filters={"email_id": "gc.dealer@example.com"}, pluck="parent"
		)
		shop_as_a_guest_shopper("gc.dealer@example.com")

		with mock.patch("frappe.sendmail"):
			order = frappe.get_doc("Sales Order", checkout.place_order())

		self.assertEqual(order.grand_total, 2 * PRICE)
		self.assertNotEqual(order.customer, "GC Dealer")
		self.assertEqual(
			frappe.get_all("Portal User", filters={"parent": "GC Dealer"}, pluck="user"), portal_before
		)
		self.assertEqual(
			frappe.get_all("Contact Email", filters={"email_id": "gc.dealer@example.com"}, pluck="parent"),
			contacts_before,
		)
		dealer_orders = frappe.get_all("Sales Order", filters={"customer": "GC Dealer"}, pluck="name")
		self.assertNotIn(order.name, dealer_orders)

	def test_one_shopper_cannot_read_anothers_order(self):
		shop_as_a_guest_shopper("first.guest@example.com")
		with mock.patch("frappe.sendmail"):
			order = frappe.get_doc("Sales Order", checkout.place_order())
		other = shopper.make_shopper()
		# The ERP's portal rule reads the session user, whatever user is passed.
		frappe.set_user(other)

		self.assertFalse(frappe.has_website_permission(order, "read", other))

	def test_signing_in_with_the_guests_email_shows_the_guest_order_in_that_account(self):
		shop_as_a_guest_shopper("later.signin@example.com")
		with mock.patch("frappe.sendmail"):
			order = frappe.get_doc("Sales Order", checkout.place_order())
		frappe.set_user("later.signin@example.com")
		self.assertFalse(frappe.has_website_permission(order, "read", "later.signin@example.com"))

		with mock.patch.object(frappe.db, "commit"):
			claim.claim_guest_orders()

		self.assertTrue(frappe.has_website_permission(order, "read", "later.signin@example.com"))

	def test_an_order_cannot_be_placed_before_the_details_are_in(self):
		user = shopper.make_shopper()
		frappe.set_user(user)
		update_cart(ITEM, 1)

		with self.assertRaisesRegex(frappe.ValidationError, "Enter your email and address first"):
			checkout.place_order()

	def test_a_fourth_order_from_one_email_in_an_hour_is_refused(self):
		for _ in range(checkout.ORDERS_PER_HOUR_PER_EMAIL):
			shop_as_a_guest_shopper("spam.target@example.com", qty=1)
			with mock.patch("frappe.sendmail"):
				checkout.place_order()
			frappe.set_user("Administrator")
		shop_as_a_guest_shopper("spam.target@example.com", qty=1)

		with self.assertRaisesRegex(frappe.ValidationError, "Too many orders for this email address"):
			checkout.place_order()

	def test_the_clean_up_deletes_a_shopper_that_never_ordered_and_keeps_one_that_did(self):
		idle = shopper.make_shopper()
		frappe.set_user(idle)
		update_cart(ITEM, 1)
		idle_customer = shopper.shopper_customer(idle)
		frappe.set_user("Administrator")
		kept = shop_as_a_guest_shopper("kept.guest@example.com")
		with mock.patch("frappe.sendmail"):
			checkout.place_order()
		frappe.set_user("Administrator")

		with mock.patch.object(frappe.db, "commit"):
			deleted = cleanup.delete_stale_shoppers(days=-1)

		self.assertIn(idle, deleted)
		self.assertNotIn(kept, deleted)
		self.assertFalse(frappe.db.exists("User", idle))
		self.assertFalse(frappe.db.exists("Customer", idle_customer))
		self.assertTrue(frappe.db.exists("User", kept))

	def test_guest_checkout_is_on_by_default_and_off_when_the_box_is_unticked(self):
		self.assertTrue(settings.guest_checkout_enabled())

		frappe.db.set_single_value("Webshop Settings", "hub_erp_guest_checkout", 0)

		self.assertFalse(settings.guest_checkout_enabled())
