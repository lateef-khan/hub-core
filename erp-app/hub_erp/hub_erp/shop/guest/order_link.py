# License: MIT
"""The signed link that opens a guest's order without a password.

Paying never depends on this link: the guest pays in the browser session they checked out in. The link is for
later, on the order page and in the order email, to look at the order or to pay again after a failed payment.

The link is `/guest-order?order=SAL-ORD-...&exp=<unix time>&_signature=<hmac>`. The signature is Frappe's
`get_signed_params` (HMAC-SHA512 with the site's secret over the order and the expiry), so nothing is stored, a
link cannot be made for another order, and a link past its expiry is refused. `open_order` signs the browser in
as the shopper who placed the order and sends it to the order page, where the Pay button works as it does for
any customer.

What a link gives: the orders and addresses of that one guest's Customer, nothing of any other customer. Anyone
who holds the link has it, as with Shopify's order status link and WooCommerce's order key; the expiry is the
limit Odoo's and WooCommerce's links do not have. A refused link says only that it is invalid or has expired,
whichever the reason.
"""

import time
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import get_url
from frappe.utils.verified_command import get_signed_params, verify_request

from hub_erp.shop.guest.settings import order_link_days
from hub_erp.shop.guest.shopper import is_shopper, require_shopper

LINK_PATH = "/guest-order"
OPENS_PER_HOUR = 60


def order_link(order: str, now: float | None = None) -> str:
	expires = int((time.time() if now is None else now) + order_link_days() * 24 * 60 * 60)
	return get_url(f"{LINK_PATH}?{get_signed_params({'order': order, 'exp': expires})}")


def shopper_of_order(order: str) -> str | None:
	"""The shopper whose Customer owns the order, or None when the order is not a guest's."""
	customer = frappe.db.get_value("Sales Order", order, "customer")
	if not customer:
		return None
	users = frappe.get_all(
		"Portal User", filters={"parent": customer, "parenttype": "Customer"}, pluck="user"
	)
	return next((user for user in users if is_shopper(user)), None)


@frappe.whitelist(methods=["GET"])
def get_order_link(order: str) -> str:
	"""The link for the order page, for the shopper who owns the order."""
	user = require_shopper()
	if shopper_of_order(order) != user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return order_link(order)


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=OPENS_PER_HOUR, seconds=60 * 60)
def open_order(order: str, exp: str):
	"""Signs the browser in as the order's shopper and shows the order. Anyone who is signed in already and may
	read the order is left as they are."""
	if not verify_request():
		# Frappe has shown its "Invalid Link" page; it says 200.
		frappe.local.response["http_status_code"] = 403
		return
	shopper = shopper_of_order(order) if isinstance(order, str) and isinstance(exp, str) else None
	if not shopper or not exp.isdigit() or int(exp) < time.time():
		_refuse()
		return
	if frappe.session.user == "Guest" or not frappe.has_website_permission(
		frappe.get_doc("Sales Order", order), "read", frappe.session.user
	):
		frappe.local.login_manager.login_as(shopper)
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = f"/orders/{quote(order)}"


def _refuse() -> None:
	frappe.respond_as_web_page(
		_("Invalid Link"),
		_("This link is invalid or has expired."),
		http_status_code=403,
		indicator_color="red",
	)
