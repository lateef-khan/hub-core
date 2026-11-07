# License: MIT
"""Avalara AvaTax, through Avalara's own Python SDK (PyPI `Avalara`, pinned in pyproject.toml).

An estimate is a `SalesOrder` transaction with `commit` off: AvaTax prices it and keeps nothing, so asking again
for the same document name is safe. A commit is a `SalesInvoice` with `commit` on, a refund is a `ReturnInvoice`
with negative amounts that names the invoice it gives back, and a void is AvaTax's `DocVoided`.

The SDK's calls return a `requests` response, so this file reads the status code and the JSON body itself.
"""

import requests
from avalara import AvataxClient

from hub_erp.tax_service.provider import TaxProvider
from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_answer import TaxAnswer
from hub_erp.tax_service.types.tax_line import TaxLine
from hub_erp.tax_service.types.tax_request import TaxRequest
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

APP_NAME = "hub_erp"
APP_VERSION = "1"
MACHINE_NAME = "hub-core"
# Seconds. A save waits for this call, so it must not wait for AvaTax's own 20 minutes.
TIMEOUT_SECONDS = 10

ESTIMATE = "SalesOrder"
INVOICE = "SalesInvoice"
RETURN = "ReturnInvoice"
VOID_REASON = "DocVoided"
NOT_FOUND = 404


def build_client(settings: ProviderSettings) -> AvataxClient:
	"""The SDK's client for the account and environment of Tax Service Settings."""
	client = AvataxClient(
		APP_NAME, APP_VERSION, MACHINE_NAME, settings.environment.lower(), timeout_limit=TIMEOUT_SECONDS
	)
	return client.add_credentials(settings.account_id, settings.license_key)


class Avalara(TaxProvider):
	def __init__(self, settings: ProviderSettings, client=None):
		super().__init__(settings)
		self.client = client or build_client(settings)

	def estimate(self, request: TaxRequest) -> TaxAnswer:
		return self._create(self._model(request, ESTIMATE, commit=False))

	def commit(self, request: TaxRequest) -> TaxAnswer:
		return self._create(self._model(request, INVOICE, commit=True))

	def refund(self, request: TaxRequest) -> TaxAnswer:
		model = self._model(request, RETURN, commit=True)
		model["referenceCode"] = request.original_code
		model["taxOverride"] = {"type": "TaxDate", "reason": "Return", "taxDate": request.original_date}
		return self._create(model)

	def void(self, document_code: str) -> None:
		response = self._call(
			self.client.void_transaction, self.settings.company_code, document_code, {"code": VOID_REASON}
		)
		if response.status_code != NOT_FOUND:
			read(response)

	def _model(self, request: TaxRequest, kind: str, commit: bool) -> dict:
		return transaction(request, self.settings.company_code, kind, commit)

	def _create(self, model: dict) -> TaxAnswer:
		body = read(self._call(self.client.create_transaction, model))
		if body.get("totalTax") is None:
			raise TaxServiceError("The tax service answered with no tax for this document.")
		return TaxAnswer(total_tax=float(body["totalTax"]))

	def _call(self, call, *args):
		try:
			return call(*args)
		except requests.exceptions.RequestException as error:
			# The error text can hold the URL and headers, so it is left out.
			raise TaxServiceError(
				"The tax service did not answer in time. Save again in a moment."
			) from error


def read(response) -> dict:
	"""The JSON body of an answer, or a `TaxServiceError` that says what AvaTax said."""
	try:
		body = response.json()
	except ValueError:
		body = {}
	if response.status_code < 400:
		return body
	message = (body.get("error") or {}).get("message") if isinstance(body, dict) else None
	raise TaxServiceError(
		f"The tax service refused the call ({response.status_code}): {message or 'no reason given'}"
	)


def transaction(request: TaxRequest, company_code: str, kind: str, commit: bool) -> dict:
	"""AvaTax's CreateTransactionModel for a request."""
	return {
		"companyCode": company_code,
		"type": kind,
		"code": request.document_code,
		"customerCode": request.customer_code,
		"date": request.date,
		"commit": commit,
		"currencyCode": request.currency,
		"addresses": {"shipFrom": address(request.ship_from), "shipTo": address(request.ship_to)},
		"lines": [line(each) for each in request.lines],
	}


def address(place: TaxAddress) -> dict:
	return {
		"line1": place.line1,
		"line2": place.line2,
		"city": place.city,
		"region": place.region,
		"postalCode": place.postal_code,
		"country": place.country,
	}


def line(each: TaxLine) -> dict:
	row = {
		"number": each.number,
		"quantity": each.quantity,
		"amount": each.amount,
		"itemCode": each.item_code,
		"description": each.description,
	}
	if each.tax_code:
		row["taxCode"] = each.tax_code
	return row
