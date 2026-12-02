# License: MIT
"""Stand-ins for the ERP documents. A document answers `get`, `append`, `run_method` and attribute reads, and
a row answers attribute reads, as a framework document does."""

from types import SimpleNamespace


class Thrown(Exception):
	"""What `frappe.throw` raises in the tests."""


def throw(message, *_args, **_kwargs):
	raise Thrown(message)


class Row(SimpleNamespace):
	def get(self, key, default=None):
		return getattr(self, key, default)


class Doc:
	def __init__(self, doctype, **fields):
		self.__dict__.update({"name": "DOC-1", "docstatus": 0, "taxes": [], "items": [], **fields})
		self.doctype = doctype
		self.flags = Row(**self.__dict__.pop("flags", {}))
		self.recalculated_with = []

	def get(self, key, default=None):
		value = getattr(self, key, default)
		return default if value is None else value

	def set(self, key, value):
		setattr(self, key, value)

	def get_doc_before_save(self):
		return self.__dict__.get("before")

	def append(self, table, values):
		row = Row(**values)
		getattr(self, table).append(row)
		return row

	def run_method(self, name):
		# What the ERP does here is the ERP's: the tests only see what the row held when it ran.
		self.recalculated_with.append((name, [row.tax_amount for row in self.taxes]))


class FakeProvider:
	"""A tax provider that answers a set amount and keeps what it was asked. Build one per test with `answering`."""

	asked: list
	built_with: list
	tax = 0.0
	error = None

	def __init__(self, settings):
		self.settings = settings
		self.built_with.append(settings)

	def estimate(self, request):
		return self._answer("estimate", request)

	def commit(self, request):
		return self._answer("commit", request)

	def refund(self, request):
		return self._answer("refund", request)

	def void(self, document_code, is_return):
		self._answer("void", (document_code, is_return))

	def _answer(self, call, argument):
		self.asked.append((call, argument))
		if self.error:
			raise self.error
		from hub_erp.tax_service.types.tax_answer import TaxAnswer

		return TaxAnswer(total_tax=self.tax)


def provider_class(tax=0.0, error=None):
	"""A fresh provider class: `asked` lists its calls, `tax` is what it answers, `error` what it raises."""
	return type("Provider", (FakeProvider,), {"asked": [], "built_with": [], "tax": tax, "error": error})


TAX_ACCOUNT = "Sales Tax Payable - AC"
BETA_TAX_ACCOUNT = "Sales Tax Payable - BC"
ADDRESS = {
	"address_line1": "500 Main St",
	"address_line2": None,
	"city": "Seattle",
	"state": "WA",
	"pincode": "98101",
	"country": "United States",
}


class CompanyRow(Row):
	"""A row of the Companies table of Tax Service Settings."""

	def get_password(self, fieldname, raise_exception=True):
		return getattr(self, fieldname)


def company_row(company="Acme", tax_account=TAX_ACCOUNT, **values):
	return CompanyRow(
		**{
			"company": company,
			"enabled": 1,
			"environment": "Sandbox",
			"account_id": "1",
			"license_key": "key",
			"company_code": "ACME",
			"tax_account": tax_account,
			"report_sales": 0,
			**values,
		}
	)


class Site:
	"""What the hook reads from the site, and the messages it shows. `row` is the settings row of the company
	`Acme`, which the documents of `order()` belong to."""

	def __init__(self, provider, **saved):
		self.provider = provider
		self.messages = []
		self.row = company_row()
		self.saved = {
			"provider": "Fake",
			"shipping_tax_group": "",
			"companies": [self.row],
			**saved,
		}
		self.customers = {"CUST-1": {"exempt_from_sales_tax": 0}, "CUST-EXEMPT": {"exempt_from_sales_tax": 1}}


def order(doctype="Sales Order", rows=None, **fields):
	doc = Doc(
		doctype,
		**{
			"name": "SAL-ORD-1",
			"customer": "CUST-1",
			"transaction_date": "2026-11-07",
			"currency": "USD",
			"company": "Acme",
			"shipping_address_name": "ADDR",
			"company_address": "ADDR",
			"shipping_rule": None,
			"tax_not_checked": 0,
			**fields,
		},
	)
	doc.items = [Row(item_code="TM-100", item_name="Treadmill", qty=1, net_amount=1000.0, idx=1)]
	doc.taxes = (
		[Row(charge_type="Actual", account_head=TAX_ACCOUNT, description="Sales tax", tax_amount=0.0)]
		if rows is None
		else rows
	)
	return doc
