# License: MIT
"""The starting Email Template for "Send to supplier", made on every install and migrate of hub_erp (`hooks.py`).

"Send to supplier" renders the Email Template named in Buying Settings `po_email_template` against the
Purchase Order (send_to_supplier.py). This makes one starting template, "Purchase Order to Supplier", and
fills the setting with it. Both happen only on the first run, and only when there is nothing there yet: a
template that exists is never changed, so a user's edits to its subject or body last, and a setting that
names another template is left as it is. After the first run a site default records it, so a template a
user renamed or deleted is not made again and an emptied setting is not filled again.
"""

import frappe

EMAIL_TEMPLATE = "Email Template"
BUYING_SETTINGS = "Buying Settings"
SETTING = "po_email_template"
TEMPLATE_NAME = "Purchase Order to Supplier"
TEMPLATE_MADE = "hub_erp_po_email_template_made"
# Jinja over the Purchase Order's fields (Frappe renders them with the PO as the context).
SUBJECT = "Purchase Order {{ name }}"
RESPONSE = (
	"<p>Dear {{ supplier_name }},</p>"
	"<p>Please find purchase order {{ name }}, dated {{ frappe.utils.formatdate(transaction_date) }}, "
	"attached as an Excel file.</p>"
	"{% if schedule_date %}<p>We need it by {{ frappe.utils.formatdate(schedule_date) }}.</p>{% endif %}"
	"<p>Thank you.</p>"
)


def apply_po_email_template() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp, after the custom fields. Returns what it did."""
	if frappe.db.get_default(TEMPLATE_MADE):
		return []
	done = []
	if not frappe.db.exists(EMAIL_TEMPLATE, TEMPLATE_NAME):
		frappe.get_doc(
			{
				"doctype": EMAIL_TEMPLATE,
				"name": TEMPLATE_NAME,
				"reference_doctype": "Purchase Order",
				"subject": SUBJECT,
				"response": RESPONSE,
			}
		).insert()
		done.append(f"made {TEMPLATE_NAME}")
	if not frappe.db.get_single_value(BUYING_SETTINGS, SETTING):
		frappe.db.set_single_value(BUYING_SETTINGS, SETTING, TEMPLATE_NAME)
		done.append(f"set {SETTING}")
	frappe.db.set_default(TEMPLATE_MADE, "1")
	return done
