# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.shop import finished_good_settings


class ShopFinishedGoodFilterSettings(Document):
	def validate(self):
		if not self.enabled:
			return
		if not self.levels:
			frappe.throw(_("Add at least one level. The finished good is the last one."))
		seen = set()
		for row in self.levels:
			row.item_field = row.item_field.strip()
			_check_field(row, row.item_field)
			if row.item_field in seen:
				frappe.throw(_("Row {0}: {1} is a level twice.").format(row.idx, row.item_field))
			seen.add(row.item_field)
		seen = set()
		for row in self.conditions:
			row.item_field = row.item_field.strip()
			_check_field(row, row.item_field)
			if row.item_field in seen:
				frappe.throw(_("Row {0}: {1} is a filter twice.").format(row.idx, row.item_field))
			seen.add(row.item_field)
			values = finished_good_settings.value_lines(row.values)
			if not values:
				frappe.throw(_("Row {0}: add a value.").format(row.idx))
			for value in values:
				try:
					finished_good_settings.typed(row.item_field, value)
				except ValueError:
					frappe.throw(_("Row {0}: {1} is not a number.").format(row.idx, value))
			row.values = "\n".join(values)
			if row.include_children and not finished_good_settings.tree_doctype(row.item_field):
				frappe.throw(
					_("Row {0}: {1} is not a link to a tree, so it has no child groups.").format(
						row.idx, row.item_field
					)
				)
		if not self.conditions:
			frappe.msgprint(
				_(
					"No finished good filters: every Item with a default BOM is a finished good, a parent part too. "
					"Add a filter that says which Items are finished goods, for example an Item Group with its child groups."
				),
				indicator="orange",
			)


def _check_field(row, fieldname: str) -> None:
	if not finished_good_settings.is_item_field(fieldname):
		frappe.throw(_("Row {0}: Item has no field {1}.").format(row.idx, fieldname))
