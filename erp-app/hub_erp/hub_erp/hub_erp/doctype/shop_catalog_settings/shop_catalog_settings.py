# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document

from hub_erp.shop import catalog_filters


class ShopCatalogSettings(Document):
	def validate(self):
		for row in self.rows:
			_check_row(row)
		if self.rows and self.only_items_with_a_price and not _shop_price_list():
			frappe.throw(
				_('Set the Price List in Webshop Settings first: "Only items with a price" reads it.')
			)


def _check_row(row) -> None:
	"""Refuses a row that names a group twice or a group that does not exist, filters that Item cannot use, or nothing
	at all (it would list every Item). It saves the filters in one form."""
	groups = catalog_filters.item_group_names(row.item_groups)
	repeated = sorted({group for group in groups if groups.count(group) > 1})
	if repeated:
		frappe.throw(
			_("Row {0}: Item Group {1} is in the list more than once.").format(row.idx, ", ".join(repeated))
		)
	missing = sorted(
		set(groups) - set(frappe.get_all("Item Group", filters={"name": ["in", groups]}, pluck="name"))
	)
	if missing:
		frappe.throw(_("Row {0}: there is no Item Group {1}.").format(row.idx, ", ".join(missing)))
	row.item_groups = "\n".join(groups)
	row.item_filters = _check_filters(row, row.item_filters)
	row.parent_filters = _check_filters(row, row.parent_filters)
	if not (groups or row.item_filters or row.parent_filters):
		frappe.throw(
			_("Row {0}: add an Item Group or a filter. A row with neither would list every Item.").format(
				row.idx
			)
		)


def _check_filters(row, raw):
	try:
		return catalog_filters.check(raw)
	except frappe.ValidationError as error:
		# The same message again, with the row: the first one would show twice.
		frappe.clear_last_message()
		frappe.throw(_("Row {0}: {1}").format(row.idx, error))


def _shop_price_list() -> str | None:
	return frappe.db.get_single_value("Webshop Settings", "price_list")
