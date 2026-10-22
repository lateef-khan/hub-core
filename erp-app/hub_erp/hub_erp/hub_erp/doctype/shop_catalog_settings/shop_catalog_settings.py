# License: MIT

import frappe
from frappe import _
from frappe.model.document import Document


class ShopCatalogSettings(Document):
	def validate(self):
		groups = [row.item_group for row in self.item_groups]
		repeated = sorted({group for group in groups if groups.count(group) > 1})
		if repeated:
			frappe.throw(_("Item Group {0} is in the list more than once.").format(", ".join(repeated)))
		if groups and self.only_items_with_a_price and not _shop_price_list():
			frappe.throw(
				_('Set the Price List in Webshop Settings first: "Only items with a price" reads it.')
			)


def _shop_price_list() -> str | None:
	return frappe.db.get_single_value("Webshop Settings", "price_list")
