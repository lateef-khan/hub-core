# License: MIT

from hub_erp.tax_service.provider import TaxProvider
from hub_erp.tax_service.registry import build_provider
from hub_erp.tax_service.request_builder import build_request
from hub_erp.tax_service.settings import TaxServiceSettings
from hub_erp.tax_service.tax_codes import tax_code_lookup, tax_code_of_group
from hub_erp.tax_service.types.tax_request import TaxRequest


def prepare_call(doc, settings: TaxServiceSettings) -> tuple[TaxProvider, TaxRequest]:
	"""The chosen provider and the request for `doc`. Raises `TaxServiceError` when the provider is not listed or
	the document has no address to price."""
	provider = build_provider(settings.provider, settings.credentials)

	item_codes = [row.item_code for row in doc.get("items")]
	request = build_request(doc, tax_code_lookup(item_codes), tax_code_of_group(settings.shipping_tax_group))

	return provider, request
