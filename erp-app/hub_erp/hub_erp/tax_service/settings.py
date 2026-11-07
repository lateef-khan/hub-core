# License: MIT
"""Tax Service Settings, read as plain values."""

from dataclasses import dataclass

import frappe

from hub_erp.tax_service.types.provider_settings import ProviderSettings

SETTINGS = "Tax Service Settings"


@dataclass(frozen=True)
class TaxServiceSettings:
	enabled: bool
	provider: str
	# The Account the tax row of a document sits on. A document with a row on it is priced by the service.
	tax_account: str
	report_sales: bool
	# The Tax Group whose code goes with the shipping charge.
	shipping_tax_group: str
	credentials: ProviderSettings


def read_settings() -> TaxServiceSettings:
	doc = frappe.get_cached_doc(SETTINGS)
	return TaxServiceSettings(
		enabled=bool(doc.get("enabled")),
		provider=doc.get("provider") or "",
		tax_account=doc.get("tax_account") or "",
		report_sales=bool(doc.get("report_sales")),
		shipping_tax_group=doc.get("shipping_tax_group") or "",
		credentials=ProviderSettings(
			account_id=doc.get("account_id") or "",
			license_key=doc.get_password("license_key", raise_exception=False) or "",
			company_code=doc.get("company_code") or "",
			environment=doc.get("environment") or "Sandbox",
		),
	)
