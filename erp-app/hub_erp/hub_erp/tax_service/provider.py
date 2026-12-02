# License: MIT
"""What a tax provider is. Hub ERP ships one (providers/avalara.py); another app adds its own by listing its
class under `hub_erp_tax_providers` in its hooks.py (registry.py), with no change here."""

from abc import ABC, abstractmethod

from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_answer import TaxAnswer
from hub_erp.tax_service.types.tax_request import TaxRequest


class TaxProvider(ABC):
	"""A tax service. Each call either answers or raises `TaxServiceError`; none returns a guess."""

	def __init__(self, settings: ProviderSettings):
		self.settings = settings

	@abstractmethod
	def estimate(self, request: TaxRequest) -> TaxAnswer:
		"""The tax of a document, without recording a sale. For a credit note (`request.is_return`) it is the tax
		given back on its lines, a negative amount."""

	@abstractmethod
	def commit(self, request: TaxRequest) -> TaxAnswer:
		"""Records a sale (a submitted Sales Invoice) under `request.document_code`. A second call for the same code
		(the ERP undid the first submit and the user submits again) changes the sale the first one recorded."""

	@abstractmethod
	def void(self, document_code: str, is_return: bool) -> None:
		"""Takes back a sale that `commit` (or, when `is_return`, `refund`) recorded. A sale the service never had is
		already void."""

	@abstractmethod
	def refund(self, request: TaxRequest) -> TaxAnswer:
		"""Records a credit note, which gives back `request.original_code`, under `request.document_code`. A second
		call for the same code changes the first, as for `commit`."""
