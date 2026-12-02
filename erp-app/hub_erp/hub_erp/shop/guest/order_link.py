# License: MIT
"""The signed link that shows a guest's order without a password.

Paying at checkout never depends on this link: the guest pays in the browser session they checked out in. The link
is for later, on the order page and in the order email, to look at the order or to pay it after a failed payment.

The link is `/guest-order?order=SAL-ORD-...&exp=<unix time>&_signature=<hmac>`. The signature is the framework's
`get_signed_params` (HMAC-SHA512 with the site's secret over the order and the expiry), so nothing is stored, a
link cannot be made for another order, and a link past its expiry is refused. The signature is checked against the
order and expiry the method gets, so a request that sends another order next to a valid signature is refused.

The link never signs anyone in, as with Shopify's order status link. A guest sees that one order, read-only, and a
Pay button while it is unpaid and the shop takes payment at checkout (`shop/payment.py` `pay_guest_order`). Someone
signed in who may read the order goes to its order page. Someone signed in who may not stays signed in as they are
and is told to sign out first: a link sent by a stranger cannot swap their session for the stranger's shopper.
A refused link says only that it is invalid or has expired, whichever the reason.
"""

import hmac
import time
from html import escape
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, flt, get_url
from frappe.utils.verified_command import get_signed_params

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.settings import WEBSHOP_SETTINGS, order_link_days
from hub_erp.shop.guest.shopper import require_shopper, shopper_customer

LINK_PATH = "/guest-order"
SIGNATURE = "_signature"
OPENS_PER_HOUR = 60
SIGN_OUT_PATH = "/api/method/web_logout"
PAY_METHOD = "/api/method/hub_erp.shop.payment.pay_guest_order"


def order_link(order: str, now: float | None = None) -> str:
	expires = int((time.time() if now is None else now) + order_link_days() * 24 * 60 * 60)
	return get_url(f"{LINK_PATH}?{get_signed_params({'order': order, 'exp': expires})}")


def is_guest_order(order: str) -> bool:
	"""True when the order's Customer carries the email of a guest's checkout (`hub_erp_guest_email`). It does not
	depend on who may sign in to the Customer, or on whether the Customer is still in the Guest Customer Group, so
	a link keeps working after the shopper is gone and after the Customer is merged or promoted."""
	return has_guest_email(frappe.db.get_value("Sales Order", order, "customer"))


def has_guest_email(customer: str | None) -> bool:
	return bool(customer and frappe.db.get_value("Customer", customer, GUEST_EMAIL))


def verified_order(order, exp) -> bool:
	"""True when the request's signature is the link's for this order and expiry, the link has not expired, and
	the order is a guest's."""
	signature = frappe.form_dict.get(SIGNATURE)
	if not all(isinstance(value, str) for value in (order, exp, signature)) or not exp.isdigit():
		return False
	expected = get_signed_params({"order": order, "exp": exp}).rpartition(f"&{SIGNATURE}=")[2]
	if not hmac.compare_digest(expected, signature) or int(exp) < time.time():
		return False
	return is_guest_order(order)


def can_pay(doc) -> bool:
	"""True when the shop takes payment at checkout and the order is submitted, open and not paid."""
	if not cint(frappe.db.get_single_value(WEBSHOP_SETTINGS, "enable_checkout")):
		return False
	return (
		doc.docstatus == 1
		and doc.status not in ("Closed", "Completed")
		and flt(doc.per_billed) <= 0
		and flt(doc.advance_paid) < flt(doc.rounded_total or doc.grand_total)
	)


@frappe.whitelist(methods=["GET"])
def get_order_link(order: str) -> str:
	"""The link for the order page, for the shopper who owns the order."""
	user = require_shopper()
	customer = frappe.db.get_value("Sales Order", order, "customer")
	if customer != shopper_customer(user) or not has_guest_email(customer):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return order_link(order)


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=OPENS_PER_HOUR, seconds=60 * 60)
def open_order(order: str, exp: str):
	"""Shows the order of a valid link. Never signs anyone in."""
	if not verified_order(order, exp):
		refuse()
		return
	doc = frappe.get_doc("Sales Order", order)
	user = frappe.session.user
	if user == "Guest":
		frappe.respond_as_web_page(_("Order {0}").format(order), order_html(doc, exp))
	elif frappe.has_website_permission(doc, "read", user):
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = f"/orders/{quote(order)}"
	else:
		frappe.respond_as_web_page(
			_("Signed in as someone else"),
			f"<p>{escape(_('This link belongs to another shopper. Sign out, then open the link again.'))}</p>",
			http_status_code=403,
			indicator_color="orange",
			primary_action=SIGN_OUT_PATH,
			primary_label=_("Sign out"),
		)


def order_html(doc, exp: str) -> str:
	"""The order, read-only: its status, its items and its totals, and the Pay button while it can be paid."""
	rows = "".join(
		f"<tr><td>{escape(str(item.item_name))}</td><td class='text-right'>{escape(str(item.qty))}</td>"
		f"<td class='text-right'>{escape(item.get_formatted('amount', doc))}</td></tr>"
		for item in doc.items
	)
	totals = "".join(
		f"<tr><th colspan='2'>{escape(label)}</th>"
		f"<td class='text-right'>{escape(doc.get_formatted(field))}</td></tr>"
		for label, field in (
			(_("Net Total"), "net_total"),
			(_("Taxes and Charges"), "total_taxes_and_charges"),
			(_("Grand Total"), "grand_total"),
		)
	)
	html = (
		f"<p>{escape(_('Status'))}: {escape(_(doc.status))}</p>"
		f"<table class='table'><thead><tr><th>{escape(_('Item'))}</th>"
		f"<th class='text-right'>{escape(_('Qty'))}</th><th class='text-right'>{escape(_('Amount'))}</th>"
		f"</tr></thead><tbody>{rows}</tbody><tfoot>{totals}</tfoot></table>"
	)
	if can_pay(doc):
		fields = {"order": doc.name, "exp": exp, SIGNATURE: frappe.form_dict.get(SIGNATURE)}
		# A Guest session with a CSRF token must send it back with the POST (the framework's `validate_csrf_token`).
		csrf_token = frappe.session.data.get("csrf_token")
		if csrf_token:
			fields["csrf_token"] = csrf_token
		inputs = "".join(
			f"<input type='hidden' name='{name}' value='{escape(value)}'>" for name, value in fields.items()
		)
		html += (
			f"<form method='post' action='{PAY_METHOD}'>{inputs}"
			f"<button type='submit' class='btn btn-primary'>{escape(_('Pay'))}</button></form>"
		)
	return html


def refuse() -> None:
	frappe.respond_as_web_page(
		_("Invalid Link"),
		_("This link is invalid or has expired."),
		http_status_code=403,
		indicator_color="red",
	)
