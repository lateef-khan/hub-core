# License: MIT

from dataclasses import dataclass

from hub_erp.tax_service.types.provider_settings import ProviderSettings


@dataclass(frozen=True)
class CompanyRow:
	"""A row of the Companies table of Tax Service Settings, as the settings check reads it."""

	company: str
	enabled: bool
	tax_account: str
	# The company the Tax Account belongs to (an ERPNext Account belongs to one company).
	tax_account_company: str
	credentials: ProviderSettings
