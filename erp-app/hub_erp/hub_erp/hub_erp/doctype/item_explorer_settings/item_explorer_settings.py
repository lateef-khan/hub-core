# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document


class ItemExplorerSettings(Document):
	def validate(self):
		if int(self.max_rows_per_call or 0) < 1:
			frappe.throw(_("Max rows per call must be at least 1."))
		seen = set()
		for row in self.price_columns:
			label = (row.label or "").strip()
			if label.casefold() in seen:
				frappe.throw(_("Row {0}: there is a money column named {1} already.").format(row.idx, label))
			seen.add(label.casefold())
			if row.source == "Price List" and not row.price_list:
				frappe.throw(_("Row {0}: choose the Price List for {1}.").format(row.idx, label))
