# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.shipping.tracking import registry
from hub_erp.shipping.tracking.settings import SERVICES_TABLE
from hub_erp.shipping.tracking.settings_check import problems
from hub_erp.shipping.tracking.types.service_row import ServiceRow


class TrackingSettings(Document):
	def onload(self):
		# The Service list is the providers the installed apps list, so the form cannot hold it as fixed options.
		self.set_onload("provider_names", registry.provider_names())

	def validate(self):
		# A saved key reads as asterisks here, a new one as typed, a removed one as blank.
		rows = [
			ServiceRow(
				index=row.idx, service=row.service or "", enabled=bool(row.enabled), has_key=bool(row.api_key)
			)
			for row in self.get(SERVICES_TABLE) or []
		]
		found = problems(rows, registry.needs_key_of_listed())
		if found:
			frappe.throw("<br>".join(found))
