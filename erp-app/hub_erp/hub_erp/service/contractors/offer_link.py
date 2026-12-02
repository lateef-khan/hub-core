# License: MIT
"""The signed Accept and Decline links of an offer, for a contractor who answers from the email without signing in
to Field Service.

The Notification "New contractor offer" puts them in its email with the Jinja method `contractor_offer_links(doc)`
(`hooks.py` `jinja`).

A link is `/contractor-offer?offer=OFFER-00001&action=accept&exp=<unix time>&_signature=<hmac>`. The signature is
the framework's `get_signed_params` (HMAC-SHA512 with the site's secret over the offer, the action and the expiry), so nothing
is stored, and a link cannot be made for another offer or the other action. The expiry is the offer's reply time, kept
as a unix time in its `link_expires`. The signature is checked against the parameters the method gets. A link works
once: the answer moves the offer out of Offered, and a used, expired or closed link says so and changes nothing
(`offer_flow.link_state`).
"""

import hmac
import time

import frappe
from frappe.utils import cint, get_url
from frappe.utils.verified_command import get_signed_params

from hub_erp.service.contractors import offer_flow

LINK_PATH = "/contractor-offer"
SIGNATURE = "_signature"
ACCEPT = "accept"
DECLINE = "decline"
ACTIONS = (ACCEPT, DECLINE)
OFFER = "Assignment Offer"


def link(offer: str, action: str, expires: int) -> str:
	return get_url(f"{LINK_PATH}?{get_signed_params({'offer': offer, 'action': action, 'exp': expires})}")


def links(offer: str, expires: int) -> dict:
	"""The offer's two links, under the names a Notification's message uses: `accept_url` and `decline_url`."""
	return {"accept_url": link(offer, ACCEPT, expires), "decline_url": link(offer, DECLINE, expires)}


def contractor_offer_links(doc) -> dict:
	"""The Jinja method of a Notification on an Assignment Offer: `{accept_url, decline_url}`, signed for that offer."""
	return links(doc.name, cint(doc.get("link_expires")))


def signature_holds(offer, action, exp) -> bool:
	"""True when the request's signature is the link's for this offer, action and expiry."""
	signature = frappe.form_dict.get(SIGNATURE)
	if not all(isinstance(value, str) for value in (offer, action, exp, signature)) or not exp.isdigit():
		return False
	expected = get_signed_params({"offer": offer, "action": action, "exp": exp}).rpartition(f"&{SIGNATURE}=")[
		2
	]
	return hmac.compare_digest(expected, signature)


def state(offer, action, exp) -> str:
	"""What the link of the request may do (`offer_flow.link_state`)."""
	if action not in ACTIONS or not signature_holds(offer, action, exp):
		return offer_flow.LINK_INVALID
	status = frappe.db.get_value(OFFER, offer, "status")
	return offer_flow.link_state(True, status, int(exp), time.time())
