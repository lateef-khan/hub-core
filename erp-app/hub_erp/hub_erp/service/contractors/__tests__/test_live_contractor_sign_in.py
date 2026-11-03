# License: MIT
"""Checks of the sign-in of a website user on a real ERPNext site: a person with no Desk (a customer, a supplier, a
contractor) signs in through `/api/method/login`, with no mock, and the hook `get_website_user_home_page` reads their
Suppliers from the real Portal User table. Then each opens the website page `/field-service` the way a browser does, through
Frappe's own page renderer (which finds the page's controller by its file name).

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe mocked). On
a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.contractors.__tests__.test_live_contractor_sign_in

The users and Suppliers of the tests are committed, and deleted again at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests.test_api import FrappeAPITestCase, make_request
from frappe.utils import get_test_client
from frappe.utils.password import update_password

from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.contractors import settings

PASSWORD = "Sign-in 7 quietly 4 harbor!"
CONTRACTOR = "SI Contractor Repair"
OTHER_SUPPLIER = "SI Parts Supplier"
CUSTOMER_USER = "si-customer@example.com"
CONTRACTOR_USER = "si-contractor@example.com"
SUPPLIER_USER = "si-supplier@example.com"
USERS = (CUSTOMER_USER, CONTRACTOR_USER, SUPPLIER_USER)
NOT_FOR_YOU = "Field Service is for field staff and contractors. Ask the office if you need access."


def make_website_user(email):
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0],
			"user_type": "Website User",
			"send_welcome_email": 0,
		}
	).insert(ignore_permissions=True)
	update_password(user.name, PASSWORD)


def make_supplier(name, group, portal_user):
	frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": name,
			"supplier_group": group,
			"portal_users": [{"user": portal_user}],
		}
	).insert(ignore_permissions=True)


class TestContractorSignInLive(FrappeAPITestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		apply_service_fields()
		seed_service()
		group = settings.contractor_group()
		other_group = frappe.db.get_value("Supplier Group", {"is_group": 0, "name": ["!=", group]})
		for email in USERS:
			make_website_user(email)
		make_supplier(CONTRACTOR, group, CONTRACTOR_USER)
		make_supplier(OTHER_SUPPLIER, other_group, SUPPLIER_USER)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		for name in (CONTRACTOR, OTHER_SUPPLIER):
			frappe.delete_doc("Supplier", name, force=True, ignore_permissions=True)
		for email in USERS:
			frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()
		super().tearDownClass()

	def sign_in(self, email):
		# The login is rate limited by address, and every test signs in from the same one.
		frappe.cache.delete_keys("rl:")
		return self.post(self.method("login"), {"usr": email, "pwd": PASSWORD})

	def test_a_website_user_who_is_on_no_supplier_signs_in(self):
		response = self.sign_in(CUSTOMER_USER)

		self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
		self.assertEqual(response.json["message"], "No App")
		self.assertEqual(response.json["home_page"], "/me")

	def test_a_contractor_user_signs_in_and_lands_on_field_service(self):
		response = self.sign_in(CONTRACTOR_USER)

		self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
		self.assertEqual(response.json["home_page"], "/field-service")

	def test_a_supplier_user_of_no_contractor_signs_in_and_gets_frappes_landing(self):
		response = self.sign_in(SUPPLIER_USER)

		self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
		self.assertEqual(response.json["home_page"], "/portal")

	def open_field_service(self, email=None):
		"""GET `/field-service` with a browser of its own: signed in as `email`, or signed out."""
		browser = get_test_client()
		if email:
			frappe.cache.delete_keys("rl:")
			make_request(
				browser.post, args=(self.method("login"),), kwargs={"json": {"usr": email, "pwd": PASSWORD}}
			)

		return make_request(browser.get, args=("/field-service",))

	def test_a_contractor_user_opens_the_field_service_page(self):
		response = self.open_field_service(CONTRACTOR_USER)

		self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:500])
		self.assertIn('id="field-service-boot"', response.get_data(as_text=True))

	def test_a_supplier_user_of_no_contractor_is_told_field_service_is_not_for_them(self):
		response = self.open_field_service(SUPPLIER_USER)

		self.assertEqual(response.status_code, 403)
		self.assertIn(NOT_FOR_YOU, response.get_data(as_text=True))

	def test_a_customer_is_told_field_service_is_not_for_them(self):
		response = self.open_field_service(CUSTOMER_USER)

		self.assertEqual(response.status_code, 403)
		self.assertIn(NOT_FOR_YOU, response.get_data(as_text=True))

	def test_a_signed_out_visitor_goes_to_the_login_page(self):
		response = self.open_field_service()

		self.assertIn(response.status_code, (301, 302))
		self.assertEqual(response.headers["Location"], "/login?redirect-to=%2Ffield-service")
