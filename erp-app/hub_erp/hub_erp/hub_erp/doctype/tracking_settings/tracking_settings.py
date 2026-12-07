# License: MIT

import frappe
from frappe.model.document import Document

from hub_erp.shipping.tracking import registry
from hub_erp.shipping.tracking.settings import SERVICES_TABLE
from hub_erp.shipping.tracking.settings_check import problems
from hub_erp.shipping.tracking.types.service_row import ServiceRow


class TrackingSettings(Document):
	def validate(self):
		# A saved secret reads as asterisks here, a new one as typed, a removed one as blank.
		rows = [
			ServiceRow(
				index=row.idx,
				service=row.service or "",
				has_key=bool(row.api_key),
				has_secret=bool(row.secret_key),
			)
			for row in self.get(SERVICES_TABLE) or []
		]
		found = problems(rows, registry.listed(), registry.needing_secret())
		if found:
			frappe.throw("<br>".join(found))
