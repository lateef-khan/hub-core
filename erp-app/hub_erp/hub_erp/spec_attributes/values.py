# License: MIT
"""The value of an Item's spec attribute is checked with ERPNext's own checks for an Item Attribute, the ones
it runs for a variant (`erpnext/controllers/item_variant.py`): a numeric attribute needs a value inside its
range and increment, any other needs a value of its list. ERPNext checks the Item's `attributes` table only for
a template or a variant, and locks it after stock exists; `spec_attributes` is for every Item and never locks."""

import frappe

from hub_erp.spec_attributes.expected import SPEC_ATTRIBUTES

ITEM_ATTRIBUTE = "Item Attribute"


def validate_spec_values(doc, method=None) -> None:
	"""The `validate` hook of Item: throws ERPNext's own error for the first value that is not allowed.
	A row with no value is a part's attribute that is not set yet, and passes."""
	from erpnext.controllers.item_variant import validate_is_incremental, validate_item_attribute_value

	for row in doc.get(SPEC_ATTRIBUTES) or []:
		value = row.get("attribute_value")
		if not value:
			continue
		attribute = frappe.get_cached_doc(ITEM_ATTRIBUTE, row.get("attribute"))
		if attribute.numeric_values:
			validate_is_incremental(attribute, attribute.name, value, doc.name)
		else:
			allowed = [allowed.attribute_value for allowed in attribute.item_attribute_values]
			validate_item_attribute_value(allowed, attribute.name, value, doc.name, from_variant=True)
