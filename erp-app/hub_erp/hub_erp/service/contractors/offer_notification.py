# License: MIT
"""The two Notifications on a contractor's Assignment Offer, made once by `service/apply.py` (`seed_service`).

An offer (an Assignment Offer to a Supplier) is the channel by itself: the contractor answers it in Field Service, and staff answer it with
its buttons. Both Notifications are ordinary Notifications of the framework, so a company changes them in the Notification list at any
time: the text, the channel, who gets them, on or off. Both go to the offer's `party_email` (the Supplier's own
`email_id`, the email of its primary contact).

- **New contractor offer**, turned off. A company that wants the contractor emailed turns it on. It shows the job, the reply
  time, the signed Accept and Decline links (`offer_link.contractor_offer_links`, a Jinja method of `hooks.py`) and a link
  to Field Service, where the offer is also listed. It is sent for every new offer, a rule's or a person's (Book visit).
- **Contractor job accepted**, turned off. A company that wants the contractor emailed the job when the contractor accepts
  turns it on (`offers.answer` saves the offer, which a Value Change Notification sees). It has a short subject and a message
  that names the job; the text lives in the Notification, so the company writes its own there.

Each is made on the first run only, and only when a Notification of that name is not there. A site default then records
it, so a Notification the company edited, renamed or deleted is never made or changed again. A site that made "New
contractor offer" before this change keeps its old text, with no link to Field Service.
"""

import frappe

from hub_erp.service.contractors import offer_flow
from hub_erp.service.offer_rules.names import SUPPLIER

NOTIFICATION = "Notification"
OFFER = "Assignment Offer"

OFFER_NAME = "New contractor offer"
OFFER_MADE = "hub_erp_contractor_offer_notification_made"
# A booking (`offers.record_booking`) is made Accepted: there is nothing to answer. Only an offer to a contractor.
OFFER_CONDITION = f'doc.party_type == "{SUPPLIER}" and doc.status == "{offer_flow.OFFERED}"'
# Jinja over the Assignment Offer, as `doc`.
OFFER_SUBJECT = (
	'Job offer: {{ frappe.db.get_value("Task", doc.reference_name, "subject") or doc.reference_name }}'
)
OFFER_MESSAGE = (
	"{% set links = contractor_offer_links(doc) %}"
	"<p>You are offered a job: "
	'{{ frappe.db.get_value("Task", doc.reference_name, "subject") or doc.reference_name }}.</p>'
	"<p>Please answer by {{ frappe.utils.format_datetime(doc.reply_by) }}.</p>"
	'<p><a href="{{ links.accept_url }}">Accept the job</a> &nbsp; '
	'<a href="{{ links.decline_url }}">Decline the job</a></p>'
	"<p><a href=\"{{ frappe.utils.get_url('/field-service?tab=offers') }}\">Open in Field Service</a></p>"
)

ACCEPTED_NAME = "Contractor job accepted"
ACCEPTED_MADE = "hub_erp_contractor_job_notification_made"
ACCEPTED_CONDITION = f'doc.party_type == "{SUPPLIER}" and doc.status == "{offer_flow.ACCEPTED}"'
# Notification's `subject` is a Data field of 140 characters, and the framework checks that on a migrate, so the subject stays short.
ACCEPTED_SUBJECT = "Job: {{ doc.reference_name }}"
ACCEPTED_MESSAGE = (
	"<p>You have a new job: "
	'{{ frappe.db.get_value("Task", doc.reference_name, "subject") or doc.reference_name }}.</p>'
)


def apply_offer_notifications() -> list[str]:
	"""Runs after the DocTypes are synced. Returns what it made, or an empty list."""
	return make_once(
		OFFER_MADE,
		OFFER_NAME,
		{
			"enabled": 0,
			"event": "New",
			"condition": OFFER_CONDITION,
			"subject": OFFER_SUBJECT,
			"message": OFFER_MESSAGE,
		},
	) + make_once(
		ACCEPTED_MADE,
		ACCEPTED_NAME,
		{
			"enabled": 0,
			"event": "Value Change",
			"value_changed": "status",
			"condition": ACCEPTED_CONDITION,
			"subject": ACCEPTED_SUBJECT,
			"message": ACCEPTED_MESSAGE,
		},
	)


def make_once(marker: str, name: str, values: dict) -> list[str]:
	if frappe.db.get_default(marker):
		return []

	made = []
	if not frappe.db.exists(NOTIFICATION, name):
		frappe.get_doc(
			{
				"doctype": NOTIFICATION,
				"name": name,
				"document_type": OFFER,
				"channel": "Email",
				"recipients": [{"receiver_by_document_field": "party_email"}],
				**values,
			}
		).insert()
		made.append(name)

	frappe.db.set_default(marker, "1")

	return made
