# License: MIT
"""The spec attribute tables, made on every install and migrate of hub_erp (`hooks.py`): a second run changes
nothing. They are Odoo's no-variant attributes (`product.template.attribute.line` of an attribute with
`create_variant='no_variant'`): descriptive values on a part that make no variants.

- Item `spec_attributes` (Item Spec Attribute: `attribute` and `attribute_value`), at the end of the Details tab,
  after the description. Item's own `attributes` table is the variant table and is not touched.
- Item Group `spec_attributes` (Item Group Spec Attribute: `attribute`): the attributes every Item of the group
  and of its sub-groups is expected to have (`expected.py`). It is a setting: users change it at any time.

The attributes themselves, and their value lists or ranges, are the ERP's Item Attribute.
It does nothing on a site without the ERP, which has no Item.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.spec_attributes.expected import SPEC_ATTRIBUTES

ERPNEXT_APP = "erpnext"
ITEM = "Item"
ITEM_GROUP = "Item Group"
# The last field of Item's Details tab, before the Accounting tab opens. The Item table goes in that field's
# section with no Section Break of its own: the framework moves a custom Section Break after the next field that is
# not a Section Break, and there that is the Accounting Tab Break, so the section would open the Accounting tab.
ITEM_ANCHOR = "description"


def apply_spec_attributes() -> None:
	"""The `after_install` and `after_migrate` hook: makes the two tables, Item Group's in a section of its own."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return
	create_custom_fields(
		{
			ITEM: after(
				fields(
					"Item Spec Attribute",
					"The values of this part that make no variants, such as a size or a color. "
					"The Item Attribute says which values are allowed.",
				)[1:],
				ITEM_ANCHOR,
			),
			ITEM_GROUP: after(
				fields(
					"Item Group Spec Attribute",
					"The attributes every Item of this group, and of its sub-groups, is expected to have. "
					"Saving an Item adds an empty row for each one it lacks.",
				),
				last_native_field(ITEM_GROUP),
			),
		}
	)


def fields(child_doctype: str, description: str) -> list[dict]:
	return [
		{
			"fieldname": "hub_erp_spec_attributes_section",
			"fieldtype": "Section Break",
			"label": "Specification Attributes",
		},
		{
			"fieldname": SPEC_ATTRIBUTES,
			"fieldtype": "Table",
			"label": "Specification Attributes",
			"options": child_doctype,
			"description": description,
		},
	]
