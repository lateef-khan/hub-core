# License: MIT
"""Placing the order of a guest shopper.

`place_order` stands in for Webshop's `place_order` (`override_whitelisted_methods` in hooks.py). A signed-in
customer gets Webshop's method, unchanged. A shopper gets the same method after two checks (the details are in,
and this email has not placed too many orders in the last hour), and after it:

- the order's contact email is the guest's email, so the Payment Request, the gateway and the staff see a real
  address and not the shopper's reserved one;
- a User exists for that email, so the guest can sign in with the email link later (the framework sends no link to an
  email without a User). The User has no password and gets no welcome email. The framework caps new Users an hour
  (`throttle_user_limit`); past the cap the order stands and the guest has the mailed link only. When the email is
  the email of a Contact of an account (a Customer that is not a guest Customer), no User is made: the framework would
  write the guest's typed name over the Contact's name, even when the Contact has a User under another email. The
  guest keeps the mailed link, and staff invite the account's person the usual way;
- with a Guest Customer Group set, the email is matched (`join_email`). An email no Contact has yet gets a Contact
  linked to the guest's Customer, so a later sign-in with the email finds that Customer (Webshop's `get_party`) and
  the ERP makes no other Customer for it. An email that an account (a Customer that is not a guest Customer) has, on a
  Contact or as a Portal User, puts a note on the timeline of the order and of the guest's Customer: "Same email as
  <account>". The order stays on the guest's Customer at the guest's prices, and is never moved to the account. With no
  Guest Customer Group, nothing is matched. The reply is the same whether or not the email matched, so a stranger
  cannot learn which emails have an account or orders. The daily fold (`fold.py`) later merges the guest Customers of
  one email;
- the guest gets an email with the order and its signed link (`order_link.py`).

Payment is not here. The page sends the guest straight on to the Pay step in the same session, and the Payment
Request, the gateway and the two v16 fixes are Webshop's and `shop/payment.py`, for whichever Payment Gateway
Account Webshop Settings names.
"""

import frappe
from frappe import _
from frappe.contacts.doctype.contact.contact import get_contact_name
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, now_datetime
from webshop.webshop.shopping_cart.cart import place_order as webshop_place_order

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.details import details_ready
from hub_erp.shop.guest.guest_customer import is_guest_customer
from hub_erp.shop.guest.order_link import order_link
from hub_erp.shop.guest.settings import guest_customer_group, order_link_days
from hub_erp.shop.guest.shopper import SHOPPER_ROLE, is_shopper, require_shopper, shopper_customer

ORDERS_PER_HOUR_PER_IP = 20
ORDERS_PER_HOUR_PER_EMAIL = 3
JOIN_SAVEPOINT = "hub_erp_guest_join_email"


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
	full_name = frappe.db.get_value("Customer", customer, "customer_name")
	try:
		ensure_account(email, full_name)
	except frappe.ValidationError:
		# The framework's cap on new Users an hour. The order is placed; the guest still has the link in the mail.
		frappe.clear_messages()
		frappe.log_error(title="Guest account could not be made", message=frappe.get_traceback())

	if guest_customer_group():
		frappe.db.savepoint(JOIN_SAVEPOINT)
		try:
			join_email(order, customer, email, full_name)
		except Exception:  # noqa: BLE001 - the order is placed; the failure goes to the Error Log
			frappe.db.rollback(save_point=JOIN_SAVEPOINT)
			frappe.clear_messages()
			frappe.log_error(title="Guest order email could not be matched", message=frappe.get_traceback())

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
	"""True when a Contact with this email is linked to a Customer that is not a guest Customer."""
	return any(not is_guest_customer(customer) for customer in contact_customers(email))


def contact_customers(email: str) -> list[str]:
	"""The Customers that a Contact with this email is linked to."""
	contacts = frappe.get_all(
		"Contact Email", filters={"parenttype": "Contact", "email_id": email}, pluck="parent"
	)
	if not contacts:
		return []

	return frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Contact", "parent": ["in", contacts], "link_doctype": "Customer"},
		pluck="link_name",
	)


def account_customers(email: str) -> list[str]:
	"""The Customers that are not guest Customers and have this email: on a linked Contact, or as the User of
	one of their Portal Users."""
	portal = frappe.get_all("Portal User", filters={"parenttype": "Customer", "user": email}, pluck="parent")
	customers = set(contact_customers(email)) | set(portal)
	return sorted(customer for customer in customers if not is_guest_customer(customer))


def join_email(order: str, customer: str, email: str, full_name: str) -> None:
	"""The email's Contact for the guest's Customer when it has none, and a note when an account has the email."""
	if not get_contact_name(email):
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": full_name,
				"email_ids": [{"email_id": email, "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer}],
			}
		).insert(ignore_permissions=True)

	accounts = account_customers(email)
	if not accounts:
		return

	note = _("Same email as {0}").format(", ".join(accounts))
	for doctype, name in (("Sales Order", order), ("Customer", customer)):
		# A timeline note for the staff. A shopper cannot read it: Website Users have no Desk read on either DocType.
		frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Info",
				"reference_doctype": doctype,
				"reference_name": name,
				"content": note,
			}
		).insert(ignore_permissions=True)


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
