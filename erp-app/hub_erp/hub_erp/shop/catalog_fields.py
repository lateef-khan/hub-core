# License: MIT
"""The mark of the catalog rule on Website Item (`shop/catalog_rule.py`): a Check, `published_by_catalog_rule`.

The rule sets it on the Website Items it makes, and changes only those. A person takes one over by unticking it, and
a Website Item that a person made has it off from the start. The framework's `create_custom_fields` makes a field that is
missing and brings one that is there back to this declaration, so a second run changes nothing.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.shop.catalog_rule import MARK, WEBSITE_ITEM


def apply_catalog_fields() -> None:
	create_custom_fields(
		{
			WEBSITE_ITEM: [
				{
					"fieldname": MARK,
					"fieldtype": "Check",
					"label": "Published by the catalog rule",
					"description": (
						"Set by the rule in Shop Catalog Settings. The rule publishes and unpublishes this Website "
						"Item to follow its Item. Untick it to take the Website Item over: the rule then leaves it alone."
					),
					"insert_after": "published",
					"default": "0",
					"no_copy": 1,
					"in_standard_filter": 1,
				}
			]
		}
	)
