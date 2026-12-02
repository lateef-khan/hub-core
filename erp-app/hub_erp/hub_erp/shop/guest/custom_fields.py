# License: MIT
"""The custom fields of guest checkout.

- Webshop Settings, a "Guest checkout" section: the on/off box, the guest Customer Group and the days an order link
  works (`settings.py`).
- Customer `hub_erp_guest_email`: the email a guest typed at checkout. It is set only on the Customer that the
  guest's own session made, and it is how a later sign-in with that email finds the guest's orders
  (`claim.py`) and how the daily fold finds the guest Customers of one email (`fold.py`). It is indexed for those
  lookups.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.shop.guest.settings import (
	CUSTOMER_GROUP,
	DEFAULT_LINK_DAYS,
	ENABLED,
	LINK_DAYS,
	WEBSHOP_SETTINGS,
)

CUSTOMER = "Customer"
GUEST_EMAIL = "hub_erp_guest_email"
# The last field of Customer's primary contact block, so the email sits beside the contact's email.
CUSTOMER_ANCHOR = "email_id"


def apply_custom_fields() -> None:
	create_custom_fields(
		{
			WEBSHOP_SETTINGS: after(webshop_settings_fields(), last_native_field(WEBSHOP_SETTINGS)),
			CUSTOMER: after([guest_email_field()], CUSTOMER_ANCHOR),
		}
	)


def webshop_settings_fields() -> list[dict]:
	return [
		{"fieldname": "hub_erp_guest_section", "fieldtype": "Section Break", "label": "Guest checkout"},
		{
			"fieldname": ENABLED,
			"fieldtype": "Check",
			"label": "Allow Guest Checkout",
			"default": "1",
			"description": "A visitor adds to the cart and pays with an email and an address, with no account.",
		},
		{
			"fieldname": CUSTOMER_GROUP,
			"fieldtype": "Link",
			"options": "Customer Group",
			"label": "Guest Customer Group",
			"depends_on": f"eval:doc.{ENABLED}",
			"description": "The Customer Group of a guest's Customer. Empty: the Default Customer Group above.",
		},
		{
			"fieldname": LINK_DAYS,
			"fieldtype": "Int",
			"label": "Guest Order Link Valid (Days)",
			"default": str(DEFAULT_LINK_DAYS),
			"depends_on": f"eval:doc.{ENABLED}",
			"description": "How long the link on a guest's order page and in the order email opens the order.",
		},
	]


def guest_email_field() -> dict:
	return {
		"fieldname": GUEST_EMAIL,
		"fieldtype": "Data",
		"options": "Email",
		"label": "Guest Checkout Email",
		"read_only": 1,
		"no_copy": 1,
		"search_index": 1,
		"description": "Set when the Customer was made by a guest checkout.",
	}
