# License: MIT
"""The three Notifications on a Task that a contractor finished, made once by `service/apply.py` (`seed_service`).

They are ordinary Notifications of the framework on the Task, so a company changes them in the Notification list at any time: the text,
the channel, who gets them, on or off. Each fires when the Task's status changes (the contractor's Finish, the office's review).

- **Contractor result to review**, turned off. An email to the office's shared inbox when a result waits for review. Hub Core
  names no company, so the Notification is made with an empty CC: a company types its shared inbox address in the CC of the
  Notification's Recipients, then turns it on. A comment at the top of its message says so. Until then the Service Desk's
  "Results to review" list is the way to find results.
- **Result sent back**, turned on. An email to the contractor (the Task's `contractor_email`, the Supplier's own `email_id`) with
  the office's note (`review.send_back_result`).
- **Result approved**, turned off. A company that wants the contractor emailed when the office approves turns it on.

Each is made on the first run only, and only when a Notification of that name is not there. A site default then records it,
so a Notification the company edited, renamed or deleted is never made or changed again (`offer_notification.make_once`).
Notification's `subject` is a Data field of 140 characters, and the framework checks that on a migrate, so the subjects stay short.
"""

from hub_erp.service.contractors.offer_notification import make_once

TASK = "Task"
EMAIL = "Email"
# The company fills the CC in: Hub Core names no company.
OFFICE_INBOX = [{"cc": ""}]
CONTRACTOR = [{"receiver_by_document_field": "contractor_email"}]

WAITING_NAME = "Contractor result to review"
SENT_BACK_NAME = "Result sent back"
APPROVED_NAME = "Result approved"

# The text is Jinja over the Task, as `doc`. The condition is Python over it.
NOTIFICATIONS = {
	WAITING_NAME: {
		"marker": "hub_erp_result_waiting_notification_made",
		"enabled": 0,
		"channel": EMAIL,
		"recipients": OFFICE_INBOX,
		"condition": 'doc.status == "Pending Review" and doc.contractor',
		"subject": "Result to review: {{ doc.name }}",
		"message": (
			"<!-- Type your shared inbox address in CC (Recipients), then turn this Notification on. -->"
			"<p>{{ doc.contractor }} finished {{ doc.subject }}. Please review the result.</p>"
		),
	},
	SENT_BACK_NAME: {
		"marker": "hub_erp_result_sent_back_notification_made",
		"enabled": 1,
		"channel": EMAIL,
		"recipients": CONTRACTOR,
		"condition": 'doc.status == "Working" and doc.review_note',
		"subject": "Result sent back: {{ doc.name }}",
		"message": (
			"<p>The office sent back your result for {{ doc.subject }}.</p>"
			"<p>{{ doc.review_note | e }}</p>"
			"<p><a href=\"{{ frappe.utils.get_url('/field-service') }}\">Open in Field Service</a></p>"
		),
	},
	APPROVED_NAME: {
		"marker": "hub_erp_result_approved_notification_made",
		"enabled": 0,
		"channel": EMAIL,
		"recipients": CONTRACTOR,
		"condition": 'doc.status == "Completed" and doc.contractor',
		"subject": "Result approved: {{ doc.name }}",
		"message": "<p>The office approved your result for {{ doc.subject }}.</p>",
	},
}


def apply_review_notifications() -> list[str]:
	"""Runs after the DocTypes are synced. Returns what it made, or an empty list."""
	made = []
	for name, values in NOTIFICATIONS.items():
		made += make_once(
			values["marker"],
			name,
			{
				**{key: value for key, value in values.items() if key != "marker"},
				"document_type": TASK,
				"event": "Value Change",
				"value_changed": "status",
			},
		)

	return made
