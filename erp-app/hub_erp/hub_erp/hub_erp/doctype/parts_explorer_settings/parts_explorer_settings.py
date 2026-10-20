# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document


class PartsExplorerSettings(Document):
	def validate(self):
		if int(self.max_rows_per_call or 0) < 1:
			frappe.throw(_("Max rows per call must be at least 1."))
