# License: MIT
"""The custom field of the Shipping % extension: Shipping Rule Condition `shipping_percent`, made on every install
and migrate.

A band with a Shipping % above 0 charges that percent of the net total instead of its Shipping Amount
(`percent_shipping_rule.py`). The field sits next to the Shipping Amount in the band's grid.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERP field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SHIPPING_RULE_CONDITION = "Shipping Rule Condition"


def apply_custom_fields() -> None:
	create_custom_fields({SHIPPING_RULE_CONDITION: [shipping_percent_field()]})


def shipping_percent_field() -> dict:
	return {
		"fieldname": "shipping_percent",
		"fieldtype": "Percent",
		"label": "Shipping %",
		"description": "A percent of the net total, instead of the Shipping Amount. Leave the Shipping Amount at 0. "
		"Only when Calculate Based On is Net Total.",
		"in_list_view": 1,
		"insert_after": "shipping_amount",
	}
