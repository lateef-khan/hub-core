# License: MIT
"""The custom fields of the price floor, made on every install and migrate.

- Pricing Rule `floor_price_list` (Price List) and `block_below_floor`: the lowest price the rule allows, as the price
  on that list. Shown while Validate Applied Rule is on. Blocking is on by default; off, the person is warned.
- Selling Settings `price_floor_override_role`: the role that may save a price below a floor. Empty: nobody. It is one
  setting for the site, not a field of each rule: who may sell below the dealer price is one decision, as the
  Warranty Approver Role is one decision.
- Quotation Item and Sales Order Item `quick_price_list`: a price list to pick for the line. Picking it fills the
  line's Rate with the item's price on that list (`list_price.line_price`). Rate stays a field a person types in.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

PRICING_RULE = "Pricing Rule"
SELLING_SETTINGS = "Selling Settings"
PRICED_LINES = ("Quotation Item", "Sales Order Item")


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each follows an ERPNext field."""
	fields = {
		# After the rule description, which shows with Validate Applied Rule: the floor sits with it.
		PRICING_RULE: after(pricing_rule_fields(), "rule_description"),
		SELLING_SETTINGS: after(settings_fields(), "role_to_override_stop_action"),
	}
	for doctype in PRICED_LINES:
		fields[doctype] = after(line_fields(), "price_list_rate")
	create_custom_fields(fields)


def pricing_rule_fields() -> list[dict]:
	return [
		{
			"fieldname": "hub_erp_price_floor_section",
			"fieldtype": "Section Break",
			"label": "Price floor",
			"depends_on": "eval:doc.validate_applied_rule",
		},
		{
			"fieldname": "floor_price_list",
			"fieldtype": "Link",
			"options": "Price List",
			"label": "Floor Price List",
			"link_filters": '[["Price List", "selling", "=", 1]]',
			"description": "A line this rule matches may not be priced below the item's price on this list. "
			"Empty: no floor.",
		},
		{
			"fieldname": "block_below_floor",
			"fieldtype": "Check",
			"label": "Block below floor",
			"default": "1",
			"description": "Ticked: a Sales Order or Quotation with a line below the floor cannot be saved. "
			"Unticked: the person is warned.",
		},
	]


def settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "price_floor_override_role",
			"fieldtype": "Link",
			"options": "Role",
			"label": "Price Floor Override Role",
			"description": "A user with this role may save a price below a Pricing Rule's floor. Empty: nobody may.",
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
