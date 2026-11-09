# License: MIT

from dataclasses import dataclass, field

from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_line import TaxLine


@dataclass(frozen=True)
class TaxRequest:
	"""What a tax service is asked about one document."""

	# The ERPNext name of the document. The service files its answer under it.
	document_code: str
	customer_code: str
	# YYYY-MM-DD: the day the sale is taxed as of.
	date: str
	currency: str
	ship_from: TaxAddress
	ship_to: TaxAddress
	lines: tuple[TaxLine, ...] = field(default_factory=tuple)
	# A credit note: its lines have negative amounts.
	is_return: bool = False
	# For a return: the name of the invoice it gives back, and that invoice's date.
	original_code: str = ""
	original_date: str = ""
