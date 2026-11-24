# License: MIT
"""What a guest Customer is.

A guest Customer is the Customer of a guest's checkout, still in its place: it carries the email the guest typed
(`hub_erp_guest_email`), it is in the Guest Customer Group of Webshop Settings, it is not disabled and it has no
price list of its own. When staff move a Customer out of the group, disable it or give it a price list, it is not a
guest Customer any more: it is an account.

With no Guest Customer Group set, no Customer is a guest Customer.

This is not the same as a guest order (`order_link.is_guest_order`): an order stays a guest's order after its
Customer is promoted, so that the order's signed link keeps working.

Only a guest Customer is folded, and only into a guest Customer (`fold.py`), so a guest's order never reaches an
account's ledger, credit limit, payment terms or prices.
"""

import frappe

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.settings import guest_customer_group


def is_guest_customer(customer: str) -> bool:
	group = guest_customer_group()
	if not group:
		return False

	return bool(frappe.db.exists("Customer", {"name": customer, **guest_customer_filters(group)}))


def guest_customer_filters(group: str) -> dict:
	"""The Customer filters of a guest Customer in this Guest Customer Group."""
	return {
		GUEST_EMAIL: ["is", "set"],
		"customer_group": group,
		"disabled": 0,
		"default_price_list": ["is", "not set"],
	}
