# License: MIT
"""The "Your details" step of a guest checkout: email, name, phone and the addresses.

A guest's details go on the guest's own records and nowhere else:

- the Customer Webshop made for the shopper (`shopper.py`): its name and type, its Contact's name and phone (Webshop's
  `update_party`), and the email in `hub_erp_guest_email`;
- an Address for shipping and one for billing (a copy of the shipping one when billing is the same), linked to that
  Customer and set on the cart with Webshop's own `update_cart_address`.

The email never puts the order on another Customer. Its lookups are at Place Order (`checkout.py`): whether a User
is made for it, a Contact for it on the guest's own Customer, and a note for the staff when an account has it. A
stranger who types a dealer's email must not get the dealer's price list or terms, or put an order on the dealer's
account (Odoo makes a new partner for every guest checkout and never matches by email; Saleor attaches the order to
the matching user, which is the behaviour to avoid). The email links to an account only when its owner signs in
(`claim.py`), and the guest Customers of one email are merged with each other only (`fold.py`).
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint
from pydantic import ValidationError
from webshop.webshop.shopping_cart.cart import (
	_get_cart_quotation,
	get_party,
	update_cart_address,
	update_party,
)

from hub_erp.shop.guest.custom_fields import GUEST_EMAIL
from hub_erp.shop.guest.shopper import SHOPPER_DOMAIN, require_shopper, shopper_customer
from hub_erp.shop.guest.types.guest_details import GuestDetails
from hub_erp.shop.guest.types.guest_place import FIELD_LENGTH, GuestPlace

SAVES_PER_HOUR = 60
# What pydantic calls a field left out or left blank.
_EMPTY = {"missing", "string_too_short"}


class InvalidDetails(ValueError):
	"""The guest left a field out or typed one that cannot be right. The message is for the guest."""


def parse_details(raw) -> GuestDetails:
	"""The guest's form, checked and trimmed. Raises InvalidDetails with a message for the guest."""
	try:
		details = GuestDetails.model_validate(raw)
	except ValidationError as error:
		# pydantic's own text is technical English, so the guest gets the card's message for the first problem.
		raise InvalidDetails(_message(error.errors()[0])) from None

	if details.email.endswith(f"@{SHOPPER_DOMAIN}"):
		raise InvalidDetails(_("Enter a valid email address."))

	return details


def _message(error) -> str:
	where, kind = error["loc"], error["type"]
	if not where:
		return _("Your details are missing.")

	field = where[0]
	if field == "email":
		return _("Enter a valid email address.")

	if field in ("shipping", "billing"):
		return _place_message(where, kind, _("shipping") if field == "shipping" else _("billing"))

	if kind == "string_too_long":
		return _("{0} can have up to {1} characters.").format(_label(field), FIELD_LENGTH)

	if kind in _EMPTY and field == "full_name":
		return _("Enter your name.")

	if kind in _EMPTY and field == "phone":
		return _("Enter a phone number.")

	return _unreadable()


def _place_message(where: tuple, kind: str, place: str) -> str:
	if len(where) == 1:
		return _("Enter the {0} address.").format(place)

	if kind == "string_too_long":
		return _("{0} in the {1} address can have up to {2} characters.").format(
			_label(where[1]), place, FIELD_LENGTH
		)

	if kind in _EMPTY:
		return _("The {0} address needs a street, a city and a country.").format(place)

	return _unreadable()


def _unreadable() -> str:
	# Only a caller other than the card sends a number, a list or a field the card does not have.
	return _("Your details could not be read. Reload the page and try again.")


def _label(field: str) -> str:
	"""The card's label for a field (`public/js/guest_checkout.js`)."""
	return {
		"full_name": _("Full Name"),
		"phone": _("Phone"),
		"company_name": _("Company"),
		"line1": _("Address Line 1"),
		"line2": _("Address Line 2"),
		"city": _("City"),
		"state": _("State / Province"),
		"pincode": _("Postal Code"),
		"country": _("Country"),
	}[field]


def details_ready(customer: str | None) -> bool:
	"""True when the cart has the guest's email and both addresses, so the order can be placed."""
	if not customer or not frappe.db.get_value("Customer", customer, GUEST_EMAIL):
		return False
	cart = frappe.db.get_value(
		"Quotation",
		{"party_name": customer, "order_type": "Shopping Cart", "docstatus": 0},
		["shipping_address_name", "customer_address"],
		as_dict=True,
	)
	return bool(cart and cart.shipping_address_name and cart.customer_address)


@frappe.whitelist()
def get_form() -> dict:
	"""What the "Your details" card needs: whether the details are in, the email so far, the countries, and
	whether the shop takes payment at checkout."""
	customer = shopper_customer(require_shopper())
	return {
		"ready": details_ready(customer),
		"email": frappe.db.get_value("Customer", customer, GUEST_EMAIL) if customer else None,
		"countries": frappe.get_all("Country", pluck="name", order_by="name"),
		"country": frappe.db.get_single_value("System Settings", "country"),
		"checkout": bool(cint(frappe.db.get_single_value("Webshop Settings", "enable_checkout"))),
	}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=SAVES_PER_HOUR, seconds=60 * 60)
def save_details(details: str) -> dict:
	"""Saves the guest's details on the shopper's own Customer and puts the addresses on the cart."""
	require_shopper()
	try:
		data = parse_details(frappe.parse_json(details))
	except InvalidDetails as error:
		frappe.throw(str(error))
	for place in (data.shipping, data.billing):
		if place and not frappe.db.exists("Country", place.country):
			frappe.throw(_("Choose a country from the list."))

	party = get_party()
	if not _get_cart_quotation(party).get("items"):
		frappe.throw(_("Your cart is empty."))

	try:
		_write_details(party, data)
	except frappe.QueryDeadlockError:
		# Sent right after `start`, the save races the framework's own create_contact job for the new User. The database
		# has rolled the save back, so one more try runs against the finished Contact.
		frappe.db.rollback()
		_write_details(party, data)

	return {"ready": True}


def _write_details(party, data: GuestDetails) -> None:
	frappe.db.set_value("Customer", party.name, GUEST_EMAIL, data.email)
	# Contact.validate sets phone and mobile_no from the Contact's phone rows and blanks them when there are
	# none, so the number goes in a row first. update_party then saves the Contact and keeps it.
	_save_phone(data.phone)

	update_party(data.full_name, data.company_name or None)

	shipping = _save_address(party.name, "Shipping", data.shipping, data)
	# Webshop lists billing addresses by type, so a billing that is the shipping address gets a Billing copy.
	billing = _save_address(party.name, "Billing", data.billing or data.shipping, data)

	update_cart_address("shipping", shipping)
	update_cart_address("billing", billing)


def _save_phone(phone: str) -> None:
	"""The guest's number as the one primary phone row of their Contact, made or brought up to date."""
	contact = frappe.get_doc("Contact", frappe.db.get_value("Contact", {"email_id": frappe.session.user}))
	if contact.phone_nos:
		row = contact.phone_nos[0]
		row.update({"phone": phone, "is_primary_phone": 1, "is_primary_mobile_no": 1})
		contact.save(ignore_permissions=True)
	else:
		contact.add_phone(phone, is_primary_phone=1, is_primary_mobile_no=1, autosave=True)


def _save_address(customer: str, address_type: str, place: GuestPlace, data: GuestDetails) -> str:
	"""The Customer's Address of this type, made or brought up to date. Returns its name."""
	values = {
		"address_title": data.company_name or data.full_name,
		"address_type": address_type,
		"address_line1": place.line1,
		"address_line2": place.line2,
		"city": place.city,
		"state": place.state,
		"pincode": place.pincode,
		"country": place.country,
		"phone": data.phone,
		"email_id": data.email,
	}
	name = _existing_address(customer, address_type)
	if name:
		address = frappe.get_doc("Address", name)
		address.update(values)
	else:
		address = frappe.get_doc(
			{"doctype": "Address", **values, "links": [{"link_doctype": "Customer", "link_name": customer}]}
		)
	address.save(ignore_permissions=True)
	return address.name


def _existing_address(customer: str, address_type: str) -> str | None:
	names = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Address", "link_doctype": "Customer", "link_name": customer},
		pluck="parent",
	)
	if not names:
		return None
	return frappe.db.get_value("Address", {"name": ["in", names], "address_type": address_type}, "name")
