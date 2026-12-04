# License: MIT
"""The custom fields of the tax service.

- Quotation, Sales Order and Sales Invoice `tax_not_checked`: ticked by the `validate` hook when the tax service
  could not give a tax (estimate.py). A Sales Order or Sales Invoice with it ticked cannot be submitted (reporting.py),
  and its payment link is refused (payment_gate.py).
- Item and Item Group `tax_group`: a Tax Group. An Item with none follows its Item Group, which follows the
  group above it (tax_codes.py). Both sit under the Taxes table of their form.
- Tax Service Settings `provider`: its list is the providers the installed apps list (registry.py), written as a
  Property Setter, with an empty choice first.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, and the list is written only when it differs, so a second run changes nothing. No ERP field is changed,
hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.shared.provider_list import set_provider_list
from hub_erp.tax_service.registry import provider_names

SALES_DOCUMENTS = ("Quotation", "Sales Order", "Sales Invoice")
TAX_GROUP_DOCTYPES = ("Item", "Item Group")


def apply_custom_fields() -> None:
	fields = {doctype: [tax_not_checked_field()] for doctype in SALES_DOCUMENTS}
	fields.update({doctype: [tax_group_field(doctype)] for doctype in TAX_GROUP_DOCTYPES})

	create_custom_fields(fields)

	set_provider_list("Tax Service Settings", "provider", provider_names(), blank_first=True)


def tax_not_checked_field() -> dict:
	return {
		"fieldname": "tax_not_checked",
		"fieldtype": "Check",
		"label": "Tax not checked",
		"description": "The tax service gave no tax for this document. Save it again when the service answers (a submitted Sales Order: use Update Items again).",
		"read_only": 1,
		"no_copy": 1,
		"print_hide": 1,
		"depends_on": "tax_not_checked",
		"insert_after": "taxes_and_charges",
	}


def tax_group_field(doctype: str) -> dict:
	follows = "its Item Group" if doctype == "Item" else "the Item Group above it"
	return {
		"fieldname": "tax_group",
		"fieldtype": "Link",
		"label": "Tax Group",
		"options": "Tax Group",
		"description": f"What the tax service taxes this by. Empty: follows {follows}.",
		"insert_after": "taxes",
	}
