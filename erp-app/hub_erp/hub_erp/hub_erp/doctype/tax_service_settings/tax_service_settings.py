# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.tax_service.registry import provider_names
from hub_erp.tax_service.settings_check import problems
from hub_erp.tax_service.types.provider_settings import ProviderSettings


class TaxServiceSettings(Document):
	def onload(self):
		# The Provider list is the providers the installed apps list, so the form cannot hold it as fixed options.
		self.set_onload("provider_names", provider_names())

	def validate(self):
		found = problems(
			bool(self.enabled),
			self.provider or "",
			provider_names(),
			self.tax_account or "",
			ProviderSettings(
				account_id=self.account_id or "",
				license_key=self.get_password("license_key", raise_exception=False) or "",
				company_code=self.company_code or "",
				environment=self.environment or "Sandbox",
			),
		)
		if found:
			frappe.throw("<br>".join(found))
