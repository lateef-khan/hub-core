# License: MIT
"""The "New contractor offer" Notification, made once by `service/apply.py` (`seed_service`), turned off.

An offer (a Contractor Offer) is the channel by itself: staff answer it with its buttons. A company that wants the
contractor emailed turns this Notification on. It is the ordinary Frappe Notification, so the company changes it in
the Notification list at any time: the text, the channel, who gets it. It goes to the offer's `contractor_email` (the
Supplier's own `email_id`, the email of its primary contact) and shows the visit, the reply time and the signed Accept and Decline links
(`offer_link.contractor_offer_links`, a Jinja method of `hooks.py`).

It is made on the first run only, and only when a Notification of that name is not there. A site default then
records it, so a Notification the company edited, renamed or deleted is never made or changed again.
"""

import frappe

from hub_erp.service.contractors import offer_flow

NOTIFICATION = "Notification"
NOTIFICATION_NAME = "New contractor offer"
NOTIFICATION_MADE = "hub_erp_contractor_offer_notification_made"
# A booking (`offers.record_booking`) is made Accepted: there is nothing to answer.
CONDITION = f'doc.status == "{offer_flow.OFFERED}"'
# Jinja over the Contractor Offer, as `doc`.
SUBJECT = 'Job offer: {{ frappe.db.get_value("Task", doc.reference_name, "subject") or doc.reference_name }}'
MESSAGE = (
	"{% set links = contractor_offer_links(doc) %}"
	"<p>You are offered a job: "
	'{{ frappe.db.get_value("Task", doc.reference_name, "subject") or doc.reference_name }}.</p>'
	"<p>Please answer by {{ frappe.utils.format_datetime(doc.reply_by) }}.</p>"
	'<p><a href="{{ links.accept_url }}">Accept the job</a> &nbsp; '
	'<a href="{{ links.decline_url }}">Decline the job</a></p>'
)


def apply_offer_notification() -> list[str]:
	"""Runs after the DocTypes are synced. Returns what it made, or an empty list."""
	if frappe.db.get_default(NOTIFICATION_MADE):
		return []
	made = []
	if not frappe.db.exists(NOTIFICATION, NOTIFICATION_NAME):
		frappe.get_doc(
			{
				"doctype": NOTIFICATION,
				"name": NOTIFICATION_NAME,
				"enabled": 0,
				"document_type": "Contractor Offer",
				"event": "New",
				"condition": CONDITION,
				"channel": "Email",
				"subject": SUBJECT,
				"message": MESSAGE,
				"recipients": [{"receiver_by_document_field": "contractor_email"}],
			}
		).insert()
		made.append(NOTIFICATION_NAME)
	frappe.db.set_default(NOTIFICATION_MADE, "1")
	return made
