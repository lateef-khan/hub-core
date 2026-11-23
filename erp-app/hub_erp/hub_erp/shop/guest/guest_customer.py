# License: MIT
"""What a guest Customer is.

A guest Customer is the Customer of a guest's checkout, still in its place: it carries the email the guest typed
(`hub_erp_guest_email`), it is in the Guest Customer Group of Webshop Settings, it is not disabled and it has no
price list of its own. When staff move a Customer out of the group, disable it or give it a price list, it is not a
guest Customer any more: it is an account.

With no Guest Customer Group set, no Customer is a guest Customer.

This is not the same as a guest order (`order_link.is_guest_order`): an order stays a guest's order after its
Customer is promoted, so that the order's signed link keeps working.
"""

import frappe

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.settings import guest_customer_group


def is_guest_customer(customer: str) -> bool:
	group = guest_customer_group()
	if not group:
		return False

	row = frappe.db.get_value(
		"Customer", customer, [GUEST_EMAIL, "customer_group", "disabled", "default_price_list"], as_dict=True
	)
	return bool(
		row
		and row[GUEST_EMAIL]
		and row.customer_group == group
		and not row.disabled
		and not row.default_price_list
	)
