# License: MIT
"""Website Item is left out of the website search index, on every install and migrate of hub_erp (`hooks.py`).

The framework queues one `update_index_for_path` job for each Website Item it saves. "Publish now" on Shop Catalog Settings
saves every Item, so a catalog of thousands (Spirit's is about 9,000) goes over the framework's limit of 500 queued jobs and
fails with QueueOverloaded. The Property Setter turns `index_web_pages_for_search` off for Website Item only; other web
pages keep the site search, and the shop has its own search (`shop/search.py`).

It is applied once. The site default `hub_erp_shop_search_index_off` records that it was, so a company that wants its
shop items in the site search can turn the box back on in Customize Form and keep that.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from hub_erp.shop.catalog_rule import WEBSITE_ITEM

PROPERTY = "index_web_pages_for_search"
APPLIED = "hub_erp_shop_search_index_off"


def apply_shop_search_index() -> list[str]:
	"""Returns what it wrote; a second run returns none."""
	if frappe.db.get_default(APPLIED):
		return []
	make_property_setter(WEBSITE_ITEM, None, PROPERTY, 0, "Check", for_doctype=True)
	frappe.db.set_default(APPLIED, "1")
	return ["website item search index"]
