# License: MIT
"""Paying for a shop order on the framework version 16, where three of Webshop's payment steps fail for a customer.

A shop customer has the Customer role. Customers see their orders through the portal rule
(`has_website_permission`), not through Desk rights, and Desk rights are not safe to give them: they would
then read orders through the REST API. Two steps need more than the portal rule gives:

1. The Pay button. Webshop's order page links to the ERP's `make_payment_request`
   (webshop/templates/pages/order.html:41). Since the ERP commit a5c83dd11e (2026-02-16) it refuses a user
   without the Create right on Payment Request or the Read right on the order
   (erpnext/accounts/doctype/payment_request/payment_request.py:589-590), so a customer gets a 403.
   `make_payment_request` below stands in for it (`override_whitelisted_methods` in hooks.py). A user who
   passes the ERP's own two checks gets the ERP's method, unchanged. Anyone else gets a Payment Request
   only for a Sales Order or Sales Invoice the portal rule lets them read, made with raised rights.

2. Marking the request paid. After the card is charged, the gateway page calls the Payment Request's
   `on_payment_authorized` in the customer's session (payments/templates/pages/stripe_checkout.py:73-87),
   and Webshop's override calls `set_as_paid()`
   (webshop/webshop/doctype/override_doctype/payment_request.py:9-40). That makes a Payment Entry, which needs
   account rights a customer does not have. The gateway wraps the call in `except Exception: log_error`
   (payments/payment_gateways/doctype/stripe_settings/stripe_settings.py:251-256), so the card is charged, the
   customer sees "payment success", and the request stays "Requested" with no Payment Entry
   (frappe/payments issue 204). `PaymentRequest.set_as_paid` below runs with raised rights.

Both raise rights the way Webshop's `place_order` does (webshop/webshop/shopping_cart/cart.py:124-126, the
`system_permissions()` context manager).

A guest's signed order link (`shop/guest/order_link.py`) signs no one in, so its Pay button runs in a Guest
session. `pay_guest_order` makes the Payment Request for the link's one order, as `make_shop_payment_request`
does.

3. Paying while not signed in. Webshop's `on_payment_authorized` returns at once for a Guest session, so a customer
   who pays a Sales Order's Payment Request from its email without signing in is charged and the request stays
   "Requested". `PaymentRequest` below marks any such payment paid itself: a guest's shop order, and an order staff
   asked payment for with the Sales Order's Create > Payment Request. The Payment Entry is an advance on the order,
   and the order's Advance Payment Status becomes Fully Paid. A guest's shop order then goes back to its link; any
   other payer gets the gateway's success page. Only a gateway calls `on_payment_authorized`, after the gateway
   confirmed the payment (it is not a whitelisted method, so a request cannot call it).
"""

import frappe
from erpnext.accounts.doctype.payment_request.payment_request import (
	make_payment_request as erpnext_make_payment_request,
)
from frappe import _
from frappe.rate_limiter import rate_limit
from webshop.webshop.doctype.override_doctype.payment_request import PaymentRequest as WebshopPaymentRequest
from webshop.webshop.shopping_cart.cart import system_permissions

from hub_erp.shop.guest.order_link import can_pay, is_guest_order, order_link, refuse, verified_order

# The order pages of the shop. A Purchase Order is also readable through the portal rule (by its
# supplier) and must not get a customer's Payment Request.
SHOP_ORDER_DOCTYPES = ("Sales Order", "Sales Invoice")
SHOP_ORDER_TYPE = "Shopping Cart"
GUEST_PAYS_PER_HOUR = 20


@frappe.whitelist()
def make_payment_request(**args):
	"""Stands in for the ERP's `make_payment_request` (`override_whitelisted_methods` in hooks.py)."""
	if _passes_erpnext_checks(args.get("dt"), args.get("dn")):
		return erpnext_make_payment_request(**args)
	return make_shop_payment_request(args.get("dt"), args.get("dn"))


def make_shop_payment_request(doctype: str | None, name: str | None):
	"""The Pay button for a customer: the Payment Request for one of their shop orders, then the redirect to
	the payment gateway's page. Raises PermissionError when the portal rule does not let the user read it."""
	if doctype not in SHOP_ORDER_DOCTYPES or not name or not isinstance(name, str):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	order = frappe.get_doc(doctype, name)
	if frappe.session.user == "Guest" or not frappe.has_website_permission(
		order, "read", frappe.session.user
	):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return raised_payment_request(order)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=GUEST_PAYS_PER_HOUR, seconds=60 * 60)
def pay_guest_order(order: str, exp: str):
	"""The Pay button of a guest's signed order link: the Payment Request for that one order, then the redirect to
	the payment gateway's page. A link that is not valid, or an order that cannot be paid, is refused."""
	if not verified_order(order, exp):
		refuse()
		return None
	doc = frappe.get_doc("Sales Order", order)
	if not can_pay(doc):
		refuse()
		return None
	return raised_payment_request(doc)


def raised_payment_request(order):
	"""The Payment Request for the order, made with raised rights."""
	# Only these arguments, and the payer's email from the order and not from the caller: with raised rights,
	# nothing else of the caller's reaches the ERP. Without it the ERP uses the order's owner, and Webshop makes
	# the order with raised rights, so the gateway would get "Administrator" as the payer's email.
	with system_permissions():
		return erpnext_make_payment_request(
			dt=order.doctype,
			dn=order.name,
			submit_doc=1,
			order_type=SHOP_ORDER_TYPE,
			recipient_id=order.get("contact_email"),
		)


def _passes_erpnext_checks(doctype, name) -> bool:
	"""True when the ERP's own two permission checks (payment_request.py:589-590) would pass."""
	if not isinstance(doctype, str) or not isinstance(name, str):
		return False
	return bool(
		frappe.has_permission("Payment Request", "create") and frappe.has_permission(doctype, "read", name)
	)


class PaymentRequest(WebshopPaymentRequest):
	"""Webshop's Payment Request (`override_doctype_class` in hooks.py), with `set_as_paid` run with raised
	rights so a customer's payment makes its Payment Entry, and a Sales Order's request marked paid in a Guest session."""

	def set_as_paid(self):
		with system_permissions():
			return super().set_as_paid()

	def on_payment_authorized(self, status=None):
		if not self._is_guest_payment(status):
			return super().on_payment_authorized(status)
		self.set_as_paid()
		if is_guest_order(self.reference_name):
			return order_link(self.reference_name)
		return None

	def _is_guest_payment(self, status) -> bool:
		# A Phone request is left to Webshop: the M-Pesa callback that confirms it is not signed, so anyone could send it.
		session = getattr(frappe.local, "session", None)
		return bool(
			status in ("Authorized", "Completed")
			and session is not None
			and session.user == "Guest"
			and self.payment_channel != "Phone"
			and self.reference_doctype == "Sales Order"
		)
