# License: MIT
"""The party of a visitor who is not signed in: a Customer that is never saved.

Webshop asks for the signed-in user's party (webshop/shopping_cart/cart.py `get_party`) to price a part on the product
list and page (`product_info.get_product_info_for_website`, `website_item.get_recommended_items`) and to show the cart.
A visitor who is not signed in is the framework's user "Guest", which has no Contact, so on the first visit `get_party` made a
Customer "Guest" and a Contact "Guest-Guest" for it, with "Guest" as its Portal User (the ERP's
`website_list_for_contact.add_role_for_portal_user` runs on that row). Every visitor after that shared it.

`install()` wraps `get_party` in each Webshop module that calls it by name. For "Guest" it gives a new Customer that is
not saved and has no name, so nothing is looked up for it: Webshop and the ERP skip a party with no name (the price
list of Webshop Settings, no address, no Customer details), and the price and the empty cart a visitor sees are as
before. Every other user, a guest shopper (`shopper.py`) too, gets Webshop's own answer. Webshop's source is not ours
to edit, so hooks.py runs `install()` before every web request and every background job, as for `shop/group_stock.py`.

A site that made the Customer "Guest" before keeps it; see docs/erp-app/shop/guest-checkout/visitor-party.md to delete it.
"""

import functools
import importlib

import frappe

GUEST = "Guest"
_MARK = "_hub_erp_keeps_the_visitor_party_unsaved"
# The modules that hold Webshop's `get_party` under its own name (each but the first imports it by name).
MODULES = (
	"webshop.webshop.shopping_cart.cart",
	"webshop.webshop.shopping_cart.product_info",
	"webshop.webshop.doctype.website_item.website_item",
	"webshop.templates.pages.wishlist",
)


def visitor_party():
	"""The Customer a visitor who is not signed in prices and shops as: what Webshop would make, not saved."""
	party = frappe.new_doc("Customer")
	party.update({"customer_name": GUEST, "customer_type": "Individual"})
	return party


def wrap(original):
	"""Webshop's `get_party`, with an unsaved Customer for "Guest"."""

	@functools.wraps(original)
	def get_party(user=None):
		if (user or frappe.session.user) == GUEST:
			return visitor_party()
		return original(user)

	setattr(get_party, _MARK, True)
	return get_party


def install() -> None:
	"""Wraps Webshop's `get_party` where Webshop calls it. Safe to call again. Does nothing on a bench without
	Webshop."""
	try:
		holders = [importlib.import_module(name) for name in MODULES]
	except ModuleNotFoundError:
		return
	original = holders[0].get_party
	if getattr(original, _MARK, False):
		return
	wrapped = wrap(original)
	for module in holders:
		if getattr(module, "get_party", None) is original:
			module.get_party = wrapped
