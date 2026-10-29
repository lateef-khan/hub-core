# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.shop import catalog_filters, finished_good_settings


class ShopFinishedGoodFilterSettings(Document):
	def validate(self):
		if not self.enabled:
			return
		if not self.levels:
			frappe.throw(_("Add at least one level. The finished good is the last one."))
		seen = set()
		for row in self.levels:
			row.item_field = row.item_field.strip()
			if not finished_good_settings.is_item_field(row.item_field):
				frappe.throw(_("Row {0}: Item has no field {1}.").format(row.idx, row.item_field))
			if row.item_field in seen:
				frappe.throw(_("Row {0}: {1} is a level twice.").format(row.idx, row.item_field))
			seen.add(row.item_field)
		self.filters = catalog_filters.check(self.filters)
		if not self.filters:
			frappe.msgprint(
				_(
					"No finished good filters: every Item with a default BOM is a finished good, a parent part too. "
					"Add a filter that says which Items are finished goods, for example an Item Group with its child groups."
				),
				indicator="orange",
			)
