# License: MIT
"""The Avalara provider against AvaTax's REST v2 documentation. The SDK's client is the boundary: a fake stands in
for it, and answers the way the API does (a `requests` response). The request shapes below are copied from
Avalara's CreateTransactionModel, VoidTransactionModel and CommitTransactionModel pages."""

import datetime

import pytest
import requests

from hub_erp.tax_service.providers.avalara import Avalara, build_client
from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_line import TaxLine
from hub_erp.tax_service.types.tax_request import TaxRequest
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

SETTINGS = ProviderSettings(
	account_id="1100000000", license_key="not-a-real-key", company_code="ACME", environment="Sandbox"
)

REQUEST = TaxRequest(
	document_code="SAL-ORD-2026-00001",
	customer_code="CUST-0001",
	date="2026-11-07",
	currency="USD",
	ship_from=TaxAddress("1 Warehouse Rd", "", "Reno", "NV", "89501", "US"),
	ship_to=TaxAddress("500 Main St", "Unit 4", "Seattle", "WA", "98101", "US"),
	lines=(
		TaxLine("1", "TM-100", "Treadmill", 2, 1999.98, "P0000000"),
		TaxLine("shipping", "Shipping", "Shipping", 1, 49.0, "FR020100"),
		TaxLine("3", "BELT-1", "Belt", 1, 20.0, None),
	),
)


class FakeResponse:
	def __init__(self, status_code=200, body=None):
		self.status_code = status_code
		self._body = body if body is not None else {}

	def json(self):
		return self._body


class FakeClient:
	"""The four calls of the SDK's client that the provider uses. Each keeps what it was called with."""

	def __init__(self, answer=None, error=None):
		self.answer = answer or FakeResponse(200, {"totalTax": 0})
		self.error = error
		self.calls = []

	def create_transaction(self, model, include=None):
		return self._reply("create_transaction", model)

	def create_or_adjust_transaction(self, model, include=None):
		return self._reply("create_or_adjust_transaction", model)

	def void_transaction(self, company_code, transaction_code, model, include=None):
		return self._reply("void_transaction", company_code, transaction_code, model, include)

	def _reply(self, name, *args):
		self.calls.append((name, *args))
		if self.error:
			raise self.error
		return self.answer


def test_an_estimate_is_an_uncommitted_sales_order_filed_under_the_document_name():
	client = FakeClient(FakeResponse(200, {"totalTax": 201.05}))

	answer = Avalara(SETTINGS, client).estimate(REQUEST)

	assert answer.total_tax == 201.05
	assert client.calls == [
		(
			"create_transaction",
			{
				"companyCode": "ACME",
				"type": "SalesOrder",
				"code": "SAL-ORD-2026-00001",
				"customerCode": "CUST-0001",
				"date": "2026-11-07",
				"commit": False,
				"currencyCode": "USD",
				"addresses": {
					"shipFrom": {
						"line1": "1 Warehouse Rd",
						"line2": "",
						"city": "Reno",
						"region": "NV",
						"postalCode": "89501",
						"country": "US",
					},
					"shipTo": {
						"line1": "500 Main St",
						"line2": "Unit 4",
						"city": "Seattle",
						"region": "WA",
						"postalCode": "98101",
						"country": "US",
					},
				},
				"lines": [
					{
						"number": "1",
						"quantity": 2,
						"amount": 1999.98,
						"itemCode": "TM-100",
						"description": "Treadmill",
						"taxCode": "P0000000",
					},
					{
						"number": "shipping",
						"quantity": 1,
						"amount": 49.0,
						"itemCode": "Shipping",
						"description": "Shipping",
						"taxCode": "FR020100",
					},
					{
						"number": "3",
						"quantity": 1,
						"amount": 20.0,
						"itemCode": "BELT-1",
						"description": "Belt",
					},
				],
			},
		)
	]


def test_a_commit_is_a_committed_sales_invoice_made_or_adjusted_under_the_document_name():
	client = FakeClient(FakeResponse(200, {"totalTax": 201.05}))

	Avalara(SETTINGS, client).commit(REQUEST)

	(name, adjust) = client.calls[0]
	model = adjust["createTransactionModel"]
	assert name == "create_or_adjust_transaction"
	assert (adjust["adjustmentReason"], bool(adjust["adjustmentDescription"])) == ("Other", True)
	assert (model["type"], model["commit"], model["code"]) == ("SalesInvoice", True, "SAL-ORD-2026-00001")


RETURN_REQUEST = TaxRequest(
	document_code="ACC-SINV-2026-00009-1",
	customer_code="CUST-0001",
	date="2026-11-20",
	currency="USD",
	ship_from=REQUEST.ship_from,
	ship_to=REQUEST.ship_to,
	lines=(TaxLine("1", "TM-100", "Treadmill", 1, -999.99, "P0000000"),),
	is_return=True,
	original_code="ACC-SINV-2026-00009",
	original_date="2026-11-07",
)


def test_the_estimate_of_a_credit_note_is_an_uncommitted_return_order_taxed_as_of_the_invoice():
	client = FakeClient(FakeResponse(200, {"totalTax": -100.5}))

	answer = Avalara(SETTINGS, client).estimate(RETURN_REQUEST)

	assert answer.total_tax == -100.5
	(name, model) = client.calls[0]
	assert name == "create_transaction"
	assert (model["type"], model["commit"]) == ("ReturnOrder", False)
	assert model["referenceCode"] == "ACC-SINV-2026-00009"
	assert model["taxOverride"] == {"type": "TaxDate", "reason": "Return", "taxDate": "2026-11-07"}


def test_a_refund_is_a_return_invoice_with_negative_amounts_that_names_the_invoice_it_gives_back():
	client = FakeClient(FakeResponse(200, {"totalTax": -100.5}))

	answer = Avalara(SETTINGS, client).refund(RETURN_REQUEST)

	assert answer.total_tax == -100.5
	(name, adjust) = client.calls[0]
	model = adjust["createTransactionModel"]
	assert name == "create_or_adjust_transaction"
	assert model["type"] == "ReturnInvoice"
	assert model["commit"] is True
	assert model["code"] == "ACC-SINV-2026-00009-1"
	assert model["referenceCode"] == "ACC-SINV-2026-00009"
	assert model["taxOverride"] == {"type": "TaxDate", "reason": "Return", "taxDate": "2026-11-07"}
	assert model["lines"][0]["amount"] == -999.99


def test_a_void_names_the_company_and_the_transaction():
	client = FakeClient(FakeResponse(200, {}))

	Avalara(SETTINGS, client).void("ACC-SINV-2026-00009", is_return=False)

	assert client.calls == [
		(
			"void_transaction",
			"ACME",
			"ACC-SINV-2026-00009",
			{"code": "DocVoided"},
			{"documentType": "SalesInvoice"},
		)
	]


def test_a_void_of_a_credit_note_names_the_return_invoice_type():
	client = FakeClient(FakeResponse(200, {}))

	Avalara(SETTINGS, client).void("ACC-SINV-2026-00009-1", is_return=True)

	(_, _company, _code, _model, include) = client.calls[0]
	assert include == {"documentType": "ReturnInvoice"}


def test_a_void_of_a_sale_the_service_never_had_is_done():
	missing = FakeResponse(
		404, {"error": {"code": "EntityNotFoundError", "message": "Transaction not found."}}
	)

	Avalara(SETTINGS, FakeClient(missing)).void("ACC-SINV-2026-00009", is_return=False)


def test_the_service_refusing_a_call_gives_its_own_message():
	refused = FakeResponse(
		400, {"error": {"code": "InvalidAddress", "message": "The address is not valid.", "details": []}}
	)

	with pytest.raises(TaxServiceError, match="The address is not valid."):
		Avalara(SETTINGS, FakeClient(refused)).estimate(REQUEST)


@pytest.mark.parametrize("failure", [requests.exceptions.Timeout(), requests.exceptions.ConnectionError()])
def test_a_service_that_does_not_answer_is_a_tax_service_error(failure):
	with pytest.raises(TaxServiceError, match="did not answer"):
		Avalara(SETTINGS, FakeClient(error=failure)).estimate(REQUEST)


def test_a_gateway_error_page_with_no_correlation_id_is_a_tax_service_error(monkeypatch):
	# A proxy's 502 page has no x-correlation-id header, and the pinned SDK's logger reads that header.
	def gateway_page(*_args, **_kwargs):
		response = requests.models.Response()
		response.status_code = 502
		response._content = b"<html>Bad Gateway</html>"
		response.elapsed = datetime.timedelta(0)
		return response

	monkeypatch.setattr(requests, "post", gateway_page)

	with pytest.raises(TaxServiceError):
		Avalara(SETTINGS, build_client(SETTINGS)).estimate(REQUEST)


def test_an_answer_with_no_total_is_a_tax_service_error():
	with pytest.raises(TaxServiceError, match="no tax"):
		Avalara(SETTINGS, FakeClient(FakeResponse(200, {"status": "odd"}))).estimate(REQUEST)


def test_the_sdk_client_is_set_up_for_the_environment_with_a_ten_second_timeout():
	sandbox = build_client(SETTINGS)
	production = build_client(
		ProviderSettings(account_id="1", license_key="k", company_code="ACME", environment="Production")
	)

	assert sandbox.base_url == "https://sandbox-rest.avatax.com"
	assert production.base_url == "https://rest.avatax.com"
	assert sandbox.timeout_limit == 10
	assert sandbox.auth.username == "1100000000"
