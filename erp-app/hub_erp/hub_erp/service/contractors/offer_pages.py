# License: MIT
"""The pages a contractor sees from an offer email's link. No one is signed in.

Opening a link (GET) changes nothing: it shows the job and a button that answers it (POST), so a mail scanner that opens
every link cannot accept or decline a job. Both check the link (`offer_link.state`); a used, expired or closed link,
and one that is not valid, say so and change nothing.
"""

from html import escape

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import format_datetime

from hub_erp.service.contractors import offer_flow, offer_link, offer_portal, offers, purchase_order

OPENS_PER_HOUR = 60
ANSWER_METHOD = "/api/method/hub_erp.service.contractors.offer_pages.answer_offer"


def refusal(state: str) -> tuple[str, str]:
	"""The title and the text of a link that may not answer."""
	return {
		offer_flow.LINK_USED: (
			_("Already Answered"),
			_("This offer was already answered. Nothing was changed."),
		),
		offer_flow.LINK_EXPIRED: (
			_("Offer Expired"),
			_("The time to answer this offer has passed. Nothing was changed."),
		),
		offer_flow.LINK_CLOSED: (
			_("Offer Closed"),
			_("This job was booked or closed another way, so the offer is closed. Nothing was changed."),
		),
	}.get(state, (_("Invalid Link"), _("This link is invalid.")))


def refuse(state: str) -> None:
	title, text = refusal(state)
	frappe.respond_as_web_page(title, escape(text), http_status_code=403, indicator_color="red")


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=OPENS_PER_HOUR, seconds=60 * 60)
def open_offer(offer: str, action: str, exp: str):
	"""Shows the job of a valid link and the button that answers it."""
	state = offer_link.state(offer, action, exp)
	if state != offer_flow.LINK_OK:
		refuse(state)
		return
	accepting = action == offer_link.ACCEPT
	title = _("Accept the job?") if accepting else _("Decline the job?")
	frappe.respond_as_web_page(title, job_html(offer) + answer_form(offer, action, exp, accepting))


def job_html(offer: str) -> str:
	"""What the job is, without the customer's name or address: the visit, its model, its postal code, the reply time, and
	the pay the contractor would accept, as Field Service shows it (`offer_portal.estimates`)."""
	values = frappe.db.get_value(
		"Contractor Offer",
		offer,
		["name", "contractor", "reference_name", "reply_by", "estimate_hours"],
		as_dict=True,
	)
	subject, item_code, address = frappe.db.get_value(
		"Task", values.reference_name, ["subject", "item_code", "service_address"]
	)
	model = frappe.db.get_value("Item", item_code, "item_name") if item_code else ""
	postal_code = frappe.db.get_value("Address", address, "pincode") if address else ""
	rows = (
		(_("Job"), subject),
		(_("Item"), model),
		(_("Postal Code"), postal_code),
		(_("Answer By"), format_datetime(values.reply_by)),
		(_("Pay Estimate"), pay_text(offer_portal.estimates([values.contractor], [values]).get(offer, {}))),
	)
	return (
		"<table class='table'>"
		+ "".join(
			f"<tr><th>{escape(label)}</th><td>{escape(str(value or ''))}</td></tr>" for label, value in rows
		)
		+ "</table>"
	)


def pay_text(pay: dict) -> str:
	"""The estimate and how it adds up: "$191.50 (Visit fee $49.00 + 1.5 h × $95.00)". Blank with no estimate."""
	if not pay.get("estimate"):
		return ""
	if not pay.get("estimate_basis"):
		return pay["estimate"]

	return f"{pay['estimate']} ({pay['estimate_basis']})"


def answer_form(offer: str, action: str, exp: str, accepting: bool) -> str:
	fields = {
		"offer": offer,
		"action": action,
		"exp": exp,
		offer_link.SIGNATURE: frappe.form_dict.get(offer_link.SIGNATURE),
	}
	# A Guest session with a CSRF token must send it back with the POST (Frappe's `validate_csrf_token`).
	csrf_token = frappe.session.data.get("csrf_token")
	if csrf_token:
		fields["csrf_token"] = csrf_token
	inputs = "".join(
		f"<input type='hidden' name='{name}' value='{escape(value)}'>" for name, value in fields.items()
	)
	label = _("Accept the job") if accepting else _("Decline the job")
	style = "btn-primary" if accepting else "btn-danger"
	return (
		f"<form method='post' action='{ANSWER_METHOD}'>{inputs}"
		f"<button type='submit' class='btn {style}'>{escape(label)}</button></form>"
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=OPENS_PER_HOUR, seconds=60 * 60)
def answer_offer(offer: str, action: str, exp: str):
	"""Accepts or declines the offer of a valid link, once."""
	state = offer_link.state(offer, action, exp)
	accepting = action == offer_link.ACCEPT
	try:
		answered = state == offer_flow.LINK_OK and offers.answer(offer, accepting)
	except purchase_order.CannotAcceptOnline as refusal:
		frappe.respond_as_web_page(
			_("Cannot Accept Online"), escape(str(refusal)), http_status_code=403, indicator_color="red"
		)
		return
	if not answered:
		refuse(state if state != offer_flow.LINK_OK else offer_link.state(offer, action, exp))
		return
	if accepting:
		frappe.respond_as_web_page(
			_("Job Accepted"), escape(_("Thank you. The job is yours.")), indicator_color="green"
		)
	else:
		frappe.respond_as_web_page(
			_("Job Declined"),
			escape(_("Thank you. The job goes to another contractor.")),
			indicator_color="blue",
		)
