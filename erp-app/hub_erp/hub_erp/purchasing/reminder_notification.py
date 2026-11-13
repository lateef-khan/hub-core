# License: MIT
"""The "Draft Purchase Orders Ready" Notification, made once by `apply.apply_purchasing`.

The ordering job (`ordering/job.py`) sets a Supplier Group's `last_order_date` when it has made the group's draft
Purchase Orders. This Notification fires on that change: the users with the buyers' roles (the table's `draft_po_recipients` row,
default Purchase User, `access/choices.py`) get a bell entry (and an email) that points to the group's draft Purchase
Orders. It is the ordinary Frappe Notification, not a standard one, so
users change it in the Notification list at any time: who gets it, the text, the bell or the email, the CC.

It is made on the first run only, and only when a Notification of that name is not there. A site default then
records it, so a Notification a user edited, renamed or deleted is never made or changed again, and a later change of
the `draft_po_recipients` row does not reach it. It is not made while hub_erp installs: the company app that replaces
that row installs after hub_erp. Site setup or the first migrate makes it, once every app is installed.

It needs the site's outgoing Email Account, which the front door email setup (`front_door/email.py`) already
makes; with none, Frappe's email step fails first and skips both the email and the bell. The link filters on
Purchase Order's own `supplier_group` field, which the ordering job sets on the drafts it makes.
"""

import frappe

from hub_erp.access.choices import DRAFT_PO_RECIPIENTS, roles_for

NOTIFICATION = "Notification"
NOTIFICATION_NAME = "Draft Purchase Orders Ready"
NOTIFICATION_MADE = "hub_erp_draft_po_notification_made"
# Jinja over the Supplier Group, as `doc`. The link opens the group's draft Purchase Orders.
SUBJECT = "Draft purchase orders ready: {{ doc.name }}"
MESSAGE = (
	"<p>The draft purchase orders for {{ doc.name }} are ready.</p>"
	'<p><a href="{{ frappe.utils.get_url() }}/app/purchase-order?supplier_group={{ doc.name | urlencode }}'
	'&amp;docstatus=0">Open the drafts</a></p>'
)


def apply_reminder_notification() -> list[str]:
	"""Runs after the custom fields. Returns what it made, or an empty list."""
	if frappe.flags.in_install or frappe.db.get_default(NOTIFICATION_MADE):
		return []

	made = []
	# A buyers' role the site lacks gets no row. A site that has none of them waits for the next run.
	buyers = [role for role in roles_for(DRAFT_PO_RECIPIENTS) if frappe.db.exists("Role", role)]
	if not buyers:
		return made
	if not frappe.db.exists(NOTIFICATION, NOTIFICATION_NAME):
		frappe.get_doc(
			{
				"doctype": NOTIFICATION,
				"name": NOTIFICATION_NAME,
				"enabled": 1,
				"document_type": "Supplier Group",
				"event": "Value Change",
				"value_changed": "last_order_date",
				"channel": "Email",
				"send_system_notification": 1,
				"subject": SUBJECT,
				"message": MESSAGE,
				"recipients": [{"receiver_by_role": role} for role in buyers],
			}
		).insert()
		made.append(NOTIFICATION_NAME)
	frappe.db.set_default(NOTIFICATION_MADE, "1")
	return made
