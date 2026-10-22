# License: MIT
"""Paying for a shop order on Frappe 16, where Webshop's two payment steps fail for a customer.

A shop customer has the Customer role. Customers see their orders through the portal rule
(`has_website_permission`), not through Desk rights, and Desk rights are not safe to give them: they would
then read orders through the REST API. Two steps need more than the portal rule gives:

1. The Pay button. Webshop's order page links to ERPNext's `make_payment_request`
   (webshop/templates/pages/order.html:41). Since ERPNext commit a5c83dd11e (2026-02-16) it refuses a user
   without the Create right on Payment Request or the Read right on the order
   (erpnext/accounts/doctype/payment_request/payment_request.py:589-590), so a customer gets a 403.
   `make_payment_request` below stands in for it (`override_whitelisted_methods` in hooks.py). A user who
   passes ERPNext's own two checks gets ERPNext's method, unchanged. Anyone else gets a Payment Request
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
"""

import frappe
from erpnext.accounts.doctype.payment_request.payment_request import (
	make_payment_request as erpnext_make_payment_request,
)
from frappe import _
from webshop.webshop.doctype.override_doctype.payment_request import PaymentRequest as WebshopPaymentRequest
from webshop.webshop.shopping_cart.cart import system_permissions

# The order pages of the shop. A Purchase Order is also readable through the portal rule (by its
# supplier) and must not get a customer's Payment Request.
SHOP_ORDER_DOCTYPES = ("Sales Order", "Sales Invoice")
SHOP_ORDER_TYPE = "Shopping Cart"


@frappe.whitelist()
def make_payment_request(**args):
	"""Stands in for ERPNext's `make_payment_request` (`override_whitelisted_methods` in hooks.py)."""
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
	# Only these arguments, and the payer's email from the order and not from the caller: with raised rights,
	# nothing else of the caller's reaches ERPNext. Without it ERPNext uses the order's owner, and Webshop makes
	# the order with raised rights, so the gateway would get "Administrator" as the payer's email.
	with system_permissions():
		return erpnext_make_payment_request(
			dt=doctype,
			dn=name,
			submit_doc=1,
			order_type=SHOP_ORDER_TYPE,
			recipient_id=order.get("contact_email"),
		)


def _passes_erpnext_checks(doctype, name) -> bool:
	"""True when ERPNext's own two permission checks (payment_request.py:589-590) would pass."""
	if not isinstance(doctype, str) or not isinstance(name, str):
		return False
	return bool(
		frappe.has_permission("Payment Request", "create") and frappe.has_permission(doctype, "read", name)
	)


class PaymentRequest(WebshopPaymentRequest):
	"""Webshop's Payment Request (`override_doctype_class` in hooks.py), with `set_as_paid` run with raised
	rights so a customer's payment makes its Payment Entry."""

	def set_as_paid(self):
		with system_permissions():
			return super().set_as_paid()
