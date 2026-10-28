# License: MIT
"""The signed Accept and Decline links of an offer, for a contractor with no login, until there is a contractor portal.

A link is `/contractor-offer?offer=OFFER-00001&action=accept&exp=<unix time>&_signature=<hmac>`. The signature is
Frappe's `get_signed_params` (HMAC-SHA512 with the site's secret over the offer, the action and the expiry), so nothing
is stored, a link cannot be made for another offer or the other action, and the expiry is the offer's reply time. The
signature is checked against the parameters the method gets. A link works once: the answer moves the offer out of
Offered, and a used, expired or closed link says so and changes nothing (`offer_flow.link_state`).
"""

import hmac
import time
from html import escape

import frappe
from frappe import _
from frappe.utils import get_url
from frappe.utils.verified_command import get_signed_params

from hub_erp.service.contractors import offer_flow

LINK_PATH = "/contractor-offer"
SIGNATURE = "_signature"
ACCEPT = "accept"
DECLINE = "decline"
ACTIONS = (ACCEPT, DECLINE)
OFFER = "Contractor Offer"


def link(offer: str, action: str, expires: int) -> str:
	return get_url(f"{LINK_PATH}?{get_signed_params({'offer': offer, 'action': action, 'exp': expires})}")


def links(offer: str, expires: int) -> dict:
	"""The offer's two links, under the names an Email Template can use: `accept_url` and `decline_url`."""
	return {"accept_url": link(offer, ACCEPT, expires), "decline_url": link(offer, DECLINE, expires)}


def links_html(found: dict, reply_by: str) -> str:
	"""The links under the offer email: what the contractor clicks to answer."""
	return (
		f"<p>{escape(_('Please answer by {0}.').format(reply_by))}</p>"
		f"<p><a href='{escape(found['accept_url'])}'>{escape(_('Accept the job'))}</a>"
		f" &nbsp; <a href='{escape(found['decline_url'])}'>{escape(_('Decline the job'))}</a></p>"
	)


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
