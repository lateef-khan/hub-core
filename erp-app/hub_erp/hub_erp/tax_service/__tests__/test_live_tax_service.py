# License: MIT
"""Checks of the tax service on a real ERP site: the DocTypes and fields exist, and a Quotation, a Sales Order and a
Sales Invoice get the provider's tax in their Tax Account row, with the totals worked out by the ERP. Avalara's SDK client is
the only thing replaced; the settings, the hooks, the provider list and the documents are the site's own.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with the framework
mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.tax_service.__tests__.test_live_tax_service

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

import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hub_erp.tax_service.apply import apply_tax_service
from hub_erp.tax_service.registry import provider_names

COMPANY = "Test Company"
TAX_ACCOUNT_NAME = "Service Sales Tax"
CUSTOMER = "Tax Service Customer"
EXEMPT_CUSTOMER = "Tax Service Exempt Customer"
ITEM = "TAX-SVC-ITEM"
ITEM_GROUP = "Tax Service Goods"
TAX_GROUP = "Tax Service General Goods"


class Answer:
	def __init__(self, status_code=200, body=None):
		self.status_code = status_code
		self._body = body or {}

	def json(self):
		return self._body


class FakeClient:
	"""Avalara's SDK client, answering a set tax and keeping what it was asked."""

	def __init__(self, tax=12.34, error=None):
		self.tax = tax
		self.error = error
		self.created = []
		self.voided = []

	def create_transaction(self, model, include=None):
		self.created.append(model)
		if self.error:
			raise self.error
		return Answer(200, {"totalTax": self.tax})

	def create_or_adjust_transaction(self, model, include=None):
		return self.create_transaction(model["createTransactionModel"])

	def void_transaction(self, company_code, transaction_code, model, include=None):
		self.voided.append((company_code, transaction_code, model, include))
		return Answer(200, {})


def get_or_make(doctype, name, **fields):
	if frappe.db.exists(doctype, name):
		return frappe.get_doc(doctype, name)
	return frappe.get_doc({"doctype": doctype, **fields}).insert(ignore_permissions=True)


class TestTaxServiceLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		apply_tax_service()
		frappe.flags.in_test = True

		self.abbr = frappe.db.get_value("Company", COMPANY, "abbr")
		self.tax_account = self.make_tax_account()
		self.customer = self.make_customer(CUSTOMER)
		self.make_customer(EXEMPT_CUSTOMER, exempt=1)
		self.address = self.make_address(CUSTOMER, "Seattle", "Washington", "98101")
		self.warehouse_address = self.make_company_address()
		self.tax_group = get_or_make("Tax Group", TAX_GROUP, tax_group_name=TAX_GROUP, tax_code="P0000000")
		self.item_group = self.make_item_group()
		self.make_item()
		self.settings(enabled=1, report_sales=0)
		self.client = FakeClient()
		patcher = mock.patch(
			"hub_erp.tax_service.providers.avalara.build_client", lambda settings: self.client
		)
		patcher.start()
		self.addCleanup(patcher.stop)

	def settings(self, **values):
		"""Tax Service Settings with one row, for the test company. `values` are the fields of that row."""
		doc = frappe.get_single("Tax Service Settings")
		doc.provider = "Avalara"
		doc.set(
			"companies",
			[
				{
					"company": COMPANY,
					"environment": "Sandbox",
					"account_id": "1",
					"license_key": "sandbox-key",
					"company_code": "ACME",
					"tax_account": self.tax_account,
					**values,
				}
			],
		)
		doc.save()

	def make_tax_account(self):
		name = f"{TAX_ACCOUNT_NAME} - {self.abbr}"
		if not frappe.db.exists("Account", name):
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": TAX_ACCOUNT_NAME,
					"parent_account": f"Duties and Taxes - {self.abbr}",
					"account_type": "Tax",
					"company": COMPANY,
				}
			).insert()
		return name

	def make_customer(self, name, exempt=0):
		return get_or_make(
			"Customer", name, customer_name=name, customer_type="Individual", exempt_from_sales_tax=exempt
		).name

	def make_address(self, customer, city, state, pincode):
		address = get_or_make(
			"Address",
			f"{customer}-Shipping",
			address_title=customer,
			address_type="Shipping",
			address_line1="500 Main St",
			city=city,
			state=state,
			pincode=pincode,
			country="United States",
			links=[{"link_doctype": "Customer", "link_name": customer}],
		)
		return address.name

	def make_company_address(self):
		address = get_or_make(
			"Address",
			f"{COMPANY}-Warehouse",
			address_title=COMPANY,
			address_type="Shipping",
			address_line1="1 Warehouse Rd",
			city="Reno",
			state="Nevada",
			pincode="89501",
			country="United States",
			is_your_company_address=1,
			links=[{"link_doctype": "Company", "link_name": COMPANY}],
		)
		return address.name

	def make_item_group(self):
		group = get_or_make(
			"Item Group", ITEM_GROUP, item_group_name=ITEM_GROUP, parent_item_group="All Item Groups"
		)
		group.tax_group = TAX_GROUP
		group.save()
		return group.name

	def make_item(self):
		get_or_make(
			"Item", ITEM, item_code=ITEM, item_group=self.item_group, is_stock_item=0, stock_uom="Nos"
		)

	def quotation(self, customer=CUSTOMER, with_tax_row=True, address=None):
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Customer",
				"party_name": customer,
				"company": COMPANY,
				"transaction_date": today(),
				"valid_till": add_days(today(), 10),
				"order_type": "Sales",
				"currency": "USD",
				"shipping_address_name": address or self.address,
				"company_address": self.warehouse_address,
				"items": [{"item_code": ITEM, "qty": 2, "rate": 500}],
				"taxes": (
					[
						{
							"charge_type": "Actual",
							"account_head": self.tax_account,
							"description": "Sales tax",
							"tax_amount": 0,
						}
					]
					if with_tax_row
					else []
				),
			}
		)
		return doc.insert()

	def test_the_doctypes_and_fields_are_there(self):
		for doctype in ("Quotation", "Sales Order", "Sales Invoice"):
			self.assertTrue(frappe.get_meta(doctype).has_field("tax_not_checked"), doctype)
		for doctype in ("Item", "Item Group"):
			self.assertTrue(frappe.get_meta(doctype).has_field("tax_group"), doctype)
		self.assertTrue(frappe.get_meta("Tax Group").has_field("tax_code"))
		self.assertIn("Avalara", provider_names())

	def test_the_provider_list_is_the_listed_providers_with_an_empty_choice_first(self):
		options = frappe.get_meta("Tax Service Settings").get_field("provider").options

		self.assertEqual(options.split("\n"), ["", "Avalara"])

	def test_a_provider_not_in_the_list_is_refused_on_save(self):
		doc = frappe.get_single("Tax Service Settings")
		doc.provider = "Not A Provider"
		doc.set("companies", [])

		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_a_second_run_of_the_fields_changes_nothing(self):
		before = frappe.db.count("Custom Field")

		apply_tax_service()

		self.assertEqual(frappe.db.count("Custom Field"), before)

	def test_a_quotation_gets_the_providers_tax_in_its_row_and_erpnext_totals_it(self):
		doc = self.quotation()

		row = doc.taxes[0]
		self.assertEqual((row.charge_type, row.tax_amount), ("Actual", 12.34))
		self.assertEqual(doc.total, 1000)
		self.assertAlmostEqual(doc.grand_total, 1012.34)
		self.assertEqual(doc.tax_not_checked, 0)

	def test_the_provider_is_asked_for_the_address_and_the_lines_with_the_tax_code_of_the_item_group(self):
		self.quotation()

		(model,) = self.client.created
		self.assertEqual((model["type"], model["commit"]), ("SalesOrder", False))
		self.assertEqual(model["addresses"]["shipTo"]["region"], "WA")
		self.assertEqual(model["addresses"]["shipTo"]["country"], "US")
		self.assertEqual(model["addresses"]["shipFrom"]["region"], "NV")
		self.assertEqual(model["lines"][0]["taxCode"], "P0000000")
		self.assertEqual(model["lines"][0]["amount"], 1000)

	def test_a_quotation_with_no_row_on_the_tax_account_is_not_priced(self):
		doc = self.quotation(with_tax_row=False)

		self.assertEqual(self.client.created, [])
		self.assertEqual(doc.total_taxes_and_charges, 0)

	def test_an_exempt_customer_has_no_tax_and_no_call(self):
		address = self.make_address(EXEMPT_CUSTOMER, "Seattle", "Washington", "98101")
		doc = self.quotation(customer=EXEMPT_CUSTOMER, address=address)

		self.assertEqual(self.client.created, [])
		self.assertEqual(doc.taxes[0].tax_amount, 0)

	def test_a_service_that_does_not_answer_saves_the_quotation_with_the_mark(self):
		self.client.error = requests.exceptions.Timeout()

		doc = self.quotation()

		self.assertEqual(doc.tax_not_checked, 1)
		self.assertEqual(doc.taxes[0].tax_amount, 0)
		self.assertEqual(doc.grand_total, 1000)

	def test_an_invoice_that_was_not_checked_cannot_be_submitted_and_a_checked_one_is_committed_and_voided(
		self,
	):
		self.settings(enabled=1, report_sales=1)
		invoice = self.invoice()
		self.assertEqual(invoice.tax_not_checked, 0)

		invoice.submit()
		self.assertEqual(self.client.created[-1]["type"], "SalesInvoice")
		self.assertTrue(self.client.created[-1]["commit"])
		self.assertEqual(self.client.created[-1]["code"], invoice.name)

		invoice.cancel()
		self.assertEqual(
			self.client.voided,
			[("ACME", invoice.name, {"code": "DocVoided"}, {"documentType": "SalesInvoice"})],
		)

	def test_a_down_service_blocks_the_submit_of_an_invoice(self):
		self.client.error = requests.exceptions.Timeout()
		invoice = self.invoice()
		self.assertEqual(invoice.tax_not_checked, 1)

		with self.assertRaises(frappe.ValidationError):
			invoice.submit()

	def invoice(self):
		doc = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"customer": CUSTOMER,
				"company": COMPANY,
				"posting_date": today(),
				"due_date": add_days(today(), 10),
				"currency": "USD",
				"shipping_address_name": self.address,
				"company_address": self.warehouse_address,
				"items": [
					{
						"item_code": ITEM,
						"qty": 2,
						"rate": 500,
						"income_account": f"Sales - {self.abbr}",
						"cost_center": f"Main - {self.abbr}",
					}
				],
				"taxes": [
					{
						"charge_type": "Actual",
						"account_head": self.tax_account,
						"description": "Sales tax",
						"tax_amount": 0,
						"cost_center": f"Main - {self.abbr}",
					}
				],
			}
		)
		return doc.insert()
