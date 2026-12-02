# License: MIT
"""Tax Service Settings, read as plain values for one company.

The Provider and the Shipping Tax Group are shared. The rest is one row for each company in the Companies table (the
way the ERP keeps a value for each company, as Mode of Payment does with its accounts), so every company has its
own provider account, its own company code and its own Tax Account. This module is the one place that reads them.
"""

from dataclasses import dataclass

import frappe

from hub_erp.tax_service.types.provider_settings import ProviderSettings

SETTINGS = "Tax Service Settings"
COMPANIES_TABLE = "companies"


@dataclass(frozen=True)
class TaxServiceSettings:
	"""The settings of one company. A company with no row, or with its row off, is not enabled."""

	enabled: bool
	provider: str
	# The Account the tax row of a document sits on. A document with a row on it is priced by the service.
	tax_account: str
	report_sales: bool
	# The Tax Group whose code goes with the shipping charge.
	shipping_tax_group: str
	credentials: ProviderSettings


def read_settings(company: str | None) -> TaxServiceSettings:
	"""The settings for the documents of `company`."""
	doc = frappe.get_cached_doc(SETTINGS)
	row = next((row for row in doc.get(COMPANIES_TABLE) or [] if row.get("company") == company), None)

	return TaxServiceSettings(
		enabled=bool(row and row.get("enabled")),
		provider=doc.get("provider") or "",
		tax_account=(row.get("tax_account") if row else "") or "",
		report_sales=bool(row and row.get("report_sales")),
		shipping_tax_group=doc.get("shipping_tax_group") or "",
		credentials=credentials_of(row),
	)


def credentials_of(row) -> ProviderSettings:
	"""The provider login of a row of the Companies table (an empty login for no row)."""
	if not row:
		return ProviderSettings(account_id="", license_key="", company_code="", environment="Sandbox")

	return ProviderSettings(
		account_id=row.get("account_id") or "",
		license_key=row.get_password("license_key", raise_exception=False) or "",
		company_code=row.get("company_code") or "",
		environment=row.get("environment") or "Sandbox",
	)
