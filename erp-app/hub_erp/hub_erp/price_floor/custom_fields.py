# License: MIT
"""The custom fields of the price floor, made on every install and migrate.

- Price List `floor_price_list` (Price List): the lowest price an order on this list may have, as the item's price on
  the floor list. Retail points at Dealer and Dealer at itself. Empty: no floor for orders on this list.
- Selling Settings `price_floor_override_role`: the role that may save a price below a floor. Empty: nobody. It is one
  setting for the site, not a field of each price list: who may sell below the dealer price is one decision, as the
  Warranty Approver Role is one decision.
- Quotation Item and Sales Order Item `quick_price_list`: a price list to pick for the line. Picking it fills the
  line's Rate with the item's price on that list (`list_price.line_price`). Rate stays a field a person types in.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

PRICE_LIST = "Price List"
SELLING_SETTINGS = "Selling Settings"
PRICED_LINES = ("Quotation Item", "Sales Order Item")


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each follows an ERPNext field."""
	fields = {
		PRICE_LIST: after(price_list_fields(), "currency"),
		SELLING_SETTINGS: after(settings_fields(), "role_to_override_stop_action"),
	}
	for doctype in PRICED_LINES:
		fields[doctype] = after(line_fields(), "price_list_rate")
	create_custom_fields(fields)


def price_list_fields() -> list[dict]:
	return [
		{
			"fieldname": "floor_price_list",
			"fieldtype": "Link",
			"options": "Price List",
			"label": "Floor Price List",
			"depends_on": "eval:doc.selling",
			"link_filters": '[["Price List", "selling", "=", 1]]',
			"description": "An order on this price list may not price an item below its price on the floor list. "
			"Empty: no floor.",
		}
	]


def settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "price_floor_override_role",
			"fieldtype": "Link",
			"options": "Role",
			"label": "Price Floor Override Role",
			"description": "A user with this role may save a price below the floor of a price list. Empty: nobody may.",
		}
	]


def line_fields() -> list[dict]:
	return [
		{
			"fieldname": "quick_price_list",
			"fieldtype": "Link",
			"options": "Price List",
			"label": "Quick Price",
			"in_list_view": 1,
			"columns": 2,
			"link_filters": '[["Price List", "selling", "=", 1]]',
			"description": "Pick a price list to fill Rate with the item's price on it. You can still type any Rate.",
		}
	]
