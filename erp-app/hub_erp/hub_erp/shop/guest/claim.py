# License: MIT
"""Linking a guest's orders to the account whose owner signs in with the same email.

A guest who gave an email at checkout can sign in with the email link later (the User was made at the order,
`checkout.py`). The link proves they own the mailbox. Only then are the guest Customers that carry that email
(`hub_erp_guest_email`) given this user as a Portal User, which is how Webshop shows a customer their orders. The
guest Customers are not merged into the user's own Customer and nothing on them changes: Odoo and WooCommerce
also link only after a proof of the email (research: "Odoo eCommerce", "WooCommerce").

This never merges. With a Guest Customer Group set, the guest's first checkout links the email's Contact to the guest
Customer (`checkout.py`), so at sign-in Webshop's own `get_party` finds that Customer and makes the person its Portal
User, and the daily fold (`fold.py`) merges the email's later guest Customers into it. This link covers the rest: the
guest Customers not folded yet, and an email whose person signs in to an account (a Customer that is not a guest
Customer). An account is never merged with a guest Customer by code; staff merge them by hand in Desk when they judge
it right.

It runs at every sign-in (`on_session_creation` in hooks.py), so it must never stop one: a failure is logged.
"""

import frappe

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.shopper import is_shopper


def claim_guest_orders(login_manager=None) -> None:
	user = frappe.session.user
	if user in ("Guest", "Administrator") or is_shopper(user):
		return
	try:
		customers = frappe.get_all("Customer", filters={GUEST_EMAIL: user.lower()}, pluck="name")
		# A count, not any(): every customer is linked, not only those up to the first new link.
		new_links = sum(link_user(customer, user) for customer in customers)
		if new_links:
			# The email link signs in on a GET, which the framework does not commit by itself (it commits the session).
			frappe.db.commit()
	except Exception:  # noqa: BLE001 - a sign-in must never fail here; the failure goes to the Error Log
		frappe.log_error(title="Guest orders could not be linked at sign-in", message=frappe.get_traceback())


def link_user(customer: str, user: str) -> bool:
	"""Adds the user as a Portal User of the Customer. Returns False when they already are."""
	if frappe.db.exists("Portal User", {"parent": customer, "parenttype": "Customer", "user": user}):
		return False
	doc = frappe.get_doc("Customer", customer)
	doc.append("portal_users", {"user": user})
	doc.flags.ignore_permissions = True
	doc.flags.ignore_mandatory = True
	doc.save()
	return True
