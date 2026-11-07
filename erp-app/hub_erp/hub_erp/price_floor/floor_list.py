# License: MIT
"""The floor of a price list: the Price List field `floor_price_list` (`custom_fields.py`).

A Price List with a Floor Price List says: an order on this list may not sell an item for less than the item's price on
the floor list. Retail points at Dealer, and Dealer points at itself.
"""

import frappe

PRICE_LIST = "Price List"
FLOOR_FIELD = "floor_price_list"


def of(doc) -> str | None:
	"""The floor price list of the order's own price list, or None: the order has no floor. A disabled floor list is
	no floor, as ERPNext reads no price from a disabled list."""
	if not doc.get("selling_price_list"):
		return None

	floor = frappe.get_cached_value(PRICE_LIST, doc.selling_price_list, FLOOR_FIELD)
	if not floor or not frappe.get_cached_value(PRICE_LIST, floor, "enabled"):
		return None

	return floor
