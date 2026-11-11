# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.tax_service.registry import provider_names
from hub_erp.tax_service.settings import credentials_of
from hub_erp.tax_service.settings_check import problems
from hub_erp.tax_service.types.company_row import CompanyRow


class TaxServiceSettings(Document):
	def onload(self):
		# The Provider list is the providers the installed apps list, so the form cannot hold it as fixed options.
		self.set_onload("provider_names", provider_names())

	def validate(self):
		found = problems(self.provider or "", provider_names(), [company_row(row) for row in self.companies])
		if found:
			frappe.throw("<br>".join(found))


def company_row(row) -> CompanyRow:
	account = row.tax_account or ""

	return CompanyRow(
		company=row.company or "",
		enabled=bool(row.enabled),
		tax_account=account,
		tax_account_company=(frappe.db.get_value("Account", account, "company") or "") if account else "",
		credentials=credentials_of(row),
	)
