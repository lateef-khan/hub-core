# License: MIT
"""The guest shopper: a throwaway Website User that gives a guest a real session.

Webshop keeps a cart as a Quotation of the signed-in user, and the order page, the Pay button and the payment
gateway pages all check that user (webshop/shopping_cart/cart.py `_get_cart_quotation`, `get_party`;
webshop `PaymentRequest.on_payment_authorized` returns at once for a Guest). Frappe gives a Guest no session
of their own, so a guest who adds to the cart gets a Website User with a random address at a reserved domain,
and the browser is signed in as that user. From then on Webshop runs as for any customer, and nothing in the
cart, the order or the payment is ours. Odoo does the same job with a session that holds the cart (research:
"Odoo eCommerce"); this is the Frappe version of it.

`start` is the one method a guest can call that makes a record. It makes the User, and the Customer and
Contact that Webshop's own `get_party` makes for any new user, with the shopper as the Customer's Portal User.
It is limited per IP address, and by Frappe's own cap on new Users an hour (`throttle_user_limit` in the site
config, 60 by default; a guest is sent to the login page while the cap is hit). The Customer is in the guest
Customer Group from the start. The shopper has the Customer role only and sees only what the portal rule shows:
the orders of its own Customer. The email a guest types later never links the order to an existing Customer,
Contact or User (`details.py`); it is looked up only to decide whether the guest gets a User (`checkout.py`).

The Customer and the Contact are made here, in the same request, and not left to the first cart change. Frappe
makes a second Contact for a new User after the request, unless one with the User's email exists; if Webshop
made its Customer only after that, the cart would find the Contact without the Customer link and fail with
"Contact Person does not belong to ...".

The reserved domain `guest.invalid` can never receive mail (RFC 6761), and a person cannot prove they own
an address there, so a real person never signs in as a shopper.
"""

import secrets

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from webshop.webshop.shopping_cart.cart import get_party

from hub_erp.shop.guest.settings import guest_checkout_enabled, guest_customer_group

SHOPPER_DOMAIN = "guest.invalid"
SHOPPER_ROLE = "Customer"
# New shoppers one IP address may start in an hour. A shop behind one office address still sells.
NEW_SHOPPERS_PER_HOUR = 30


def is_shopper(user: str | None) -> bool:
	return isinstance(user, str) and user.lower().endswith(f"@{SHOPPER_DOMAIN}")


def new_shopper_email() -> str:
	"""A random address: 96 bits, so no one guesses another shopper's."""
	return f"{secrets.token_hex(12)}@{SHOPPER_DOMAIN}"


def require_shopper() -> str:
	"""The signed-in shopper's user name; anyone else gets a permission error."""
	user = frappe.session.user
	if not is_shopper(user):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return user


def shopper_customer(user: str) -> str | None:
	"""The Customer Webshop made for this shopper (the shopper is its Portal User)."""
	return frappe.db.get_value("Portal User", {"user": user, "parenttype": "Customer"}, "parent")


def make_shopper() -> str:
	"""The shopper's User, and the Customer and Contact Webshop makes for it, in the guest Customer Group."""
	email = new_shopper_email()
	name = email.split("@")[0]
	frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": _("Guest"),
			# The Customer is named after the user, so a short random last name keeps the names apart.
			"last_name": name[:6],
			# Typed by hand, so a company's first-name username rule leaves it alone (usernames/apply.py).
			"username": name,
			"user_type": "Website User",
			"send_welcome_email": 0,
			"enabled": 1,
			"roles": [{"role": SHOPPER_ROLE}],
		}
	).insert(ignore_permissions=True)
	customer = get_party(email)
	group = guest_customer_group()
	if group:
		frappe.db.set_value("Customer", customer.name, "customer_group", group)
	return email


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=NEW_SHOPPERS_PER_HOUR, seconds=60 * 60)
def start() -> dict:
	"""Signs a guest in as a new shopper. `started` is False when guest checkout is off or the caller is
	signed in already; the page then does what Webshop does for a guest (the login page)."""
	if frappe.session.user != "Guest" or not guest_checkout_enabled():
		return {"started": False}
	try:
		shopper = make_shopper()
	except frappe.ValidationError:
		# Frappe's cap on new Users an hour ("Throttled"): the guest gets the login page, as with guest checkout off.
		frappe.clear_messages()
		frappe.log_error(title="Guest shopper could not be started", message=frappe.get_traceback())
		return {"started": False}
	frappe.local.login_manager.login_as(shopper)
	return {"started": True}
