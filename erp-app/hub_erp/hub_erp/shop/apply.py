# License: MIT
"""The shop, on every install and migrate of hub_erp (`hooks.py`): site defaults, the shop look, the catalog rule's
mark on Website Item, Website Item out of the website search index, the list's indexes, the order of the apps the payment fix needs, and the custom fields of guest checkout
(shop/guest/).

It does nothing on a site without Webshop: a site that has hub_erp before the image brings Webshop gets it
from the next `install-app webshop`.
"""

import frappe

from hub_erp.shop.app_order import apply_shop_app_order
from hub_erp.shop.catalog_fields import apply_catalog_fields
from hub_erp.shop.defaults import apply_shop_defaults
from hub_erp.shop.guest.custom_fields import apply_custom_fields as apply_guest_fields
from hub_erp.shop.guest.settings import apply_defaults as apply_guest_defaults
from hub_erp.shop.indexes import apply_shop_indexes
from hub_erp.shop.search_index import apply_shop_search_index
from hub_erp.shop.theme import apply_shop_theme

WEBSHOP_APP = "webshop"


def apply_shop() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the shop, and a site setup step. Returns what it
	wrote; a second run returns none."""
	if WEBSHOP_APP not in frappe.get_installed_apps():
		return []
	apply_guest_fields()
	apply_catalog_fields()
	done = (
		apply_shop_defaults()
		+ apply_shop_search_index()
		+ apply_shop_indexes()
		+ apply_shop_theme()
		+ apply_guest_defaults()
	)
	if apply_shop_app_order():
		done.append("installed app order")
	return done
