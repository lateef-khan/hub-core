# License: MIT
"""Placing the order of a guest shopper.

`place_order` stands in for Webshop's `place_order` (`override_whitelisted_methods` in hooks.py). A signed-in
customer gets Webshop's method, unchanged. A shopper gets the same method after two checks (the details are in,
and this email has not placed too many orders in the last hour), and after it:

- the order's contact email is the guest's email, so the Payment Request, the gateway and the staff see a real
  address and not the shopper's reserved one;
- a User exists for that email, so the guest can sign in with the email link later (Frappe sends no link to an
  email without a User). The User has no password and gets no welcome email. Frappe caps new Users an hour
  (`throttle_user_limit`); past the cap the order stands and the guest has the mailed link only. When the email is
  the email of a Contact of an account (a Customer that is not a guest Customer) and that Contact has no User, no
  User is made: Frappe would write the guest's typed name over the Contact's name. The guest keeps the mailed link,
  and staff invite the account's person the usual way;
- the guest gets an email with the order and its signed link (`order_link.py`).

Payment is not here. The page sends the guest straight on to the Pay step in the same session, and the Payment
Request, the gateway and the two v16 fixes are Webshop's and `shop/payment.py`, for whichever Payment Gateway
Account Webshop Settings names.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, now_datetime
from webshop.webshop.shopping_cart.cart import place_order as webshop_place_order

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.details import details_ready
from hub_erp.shop.guest.guest_customer import is_guest_customer
from hub_erp.shop.guest.order_link import order_link
from hub_erp.shop.guest.settings import order_link_days
from hub_erp.shop.guest.shopper import SHOPPER_ROLE, is_shopper, require_shopper, shopper_customer

ORDERS_PER_HOUR_PER_IP = 20
ORDERS_PER_HOUR_PER_EMAIL = 3


@frappe.whitelist()
def place_order():
	"""Stands in for Webshop's `place_order`."""
	if not is_shopper(frappe.session.user):
		return webshop_place_order()
	return place_shopper_order()


@rate_limit(limit=ORDERS_PER_HOUR_PER_IP, seconds=60 * 60)
def place_shopper_order() -> str:
	customer = shopper_customer(require_shopper())
	if not details_ready(customer):
		frappe.throw(_("Enter your email and address first."))
	email = frappe.db.get_value("Customer", customer, GUEST_EMAIL)
	if too_many_orders(email):
		frappe.throw(_("Too many orders for this email address. Try again in an hour."))
	order = webshop_place_order()
	frappe.db.set_value("Sales Order", order, "contact_email", email, update_modified=False)
	try:
		ensure_account(email, frappe.db.get_value("Customer", customer, "customer_name"))
	except frappe.ValidationError:
		# Frappe's cap on new Users an hour. The order is placed; the guest still has the link in the mail.
		frappe.clear_messages()
		frappe.log_error(title="Guest account could not be made", message=frappe.get_traceback())
	send_order_email(order, email)
	return order


def too_many_orders(email: str) -> bool:
	"""True when this email has the most guest orders allowed in the last hour. It stops a stranger from using
	the shop to mail someone else's address, and from filling the Sales Orders."""
	recent = frappe.db.count(
		"Sales Order",
		{"contact_email": email, "creation": [">", add_to_date(now_datetime(), hours=-1)]},
	)
	return recent >= ORDERS_PER_HOUR_PER_EMAIL


def ensure_account(email: str, full_name: str) -> None:
	"""A Website User for the email when there is none, with no password and no welcome email. An existing user
	is left as it is, and so is an email that belongs to an account's Contact."""
	if frappe.db.exists("User", email) or belongs_to_account_contact(email):
		return
	frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": full_name,
			"user_type": "Website User",
			"send_welcome_email": 0,
			"enabled": 1,
			"roles": [{"role": SHOPPER_ROLE}],
		}
	).insert(ignore_permissions=True)


def belongs_to_account_contact(email: str) -> bool:
	"""True when a Contact with this email and no User is linked to a Customer that is not a guest Customer."""
	contacts = frappe.get_all(
		"Contact Email", filters={"parenttype": "Contact", "email_id": email}, pluck="parent"
	)
	if not contacts:
		return False

	without_user = frappe.get_all(
		"Contact", filters={"name": ["in", contacts], "user": ["is", "not set"]}, pluck="name"
	)
	if not without_user:
		return False

	customers = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Contact", "parent": ["in", without_user], "link_doctype": "Customer"},
		pluck="link_name",
	)
	return any(not is_guest_customer(customer) for customer in customers)


def send_order_email(order: str, email: str) -> None:
	"""Queues the order email. A mail that cannot be queued is logged, never raised: the order is placed."""
	try:
		frappe.sendmail(
			recipients=[email],
			subject=_("Your order {0}").format(order),
			template="guest_order",
			args={"order": order, "link": order_link(order), "days": order_link_days()},
			reference_doctype="Sales Order",
			reference_name=order,
		)
	except Exception:  # noqa: BLE001 - the order is placed; the failure goes to the Error Log
		frappe.log_error(title="Guest order email could not be queued", message=frappe.get_traceback())
