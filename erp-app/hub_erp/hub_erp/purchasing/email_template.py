# License: MIT
"""The starting Email Template for "Send to supplier", made once.

"Send to supplier" renders the Default Email Template of Purchase Order (Customize Form > Purchase Order >
Default Email Template, the DocType property `default_email_template`) against the PO (send_to_supplier.py).
The first run makes one starting template, "Purchase Order to Supplier", and sets that property to it with a
DocType-level Property Setter, the same one Customize Form writes. A template or a Property Setter that is
already there is left as it is, so a user's edits and choice last. After the first run a site default records
it, and nothing here runs again: a template a user renamed or deleted is not made again, and a user who
changes or clears the Default Email Template in Customize Form keeps that choice.
"""

import frappe

EMAIL_TEMPLATE = "Email Template"
PROPERTY_SETTER = "Property Setter"
PURCHASE_ORDER = "Purchase Order"
DEFAULT_TEMPLATE_PROPERTY = "default_email_template"
# Frappe names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
SETTER_NAME = f"{PURCHASE_ORDER}-main-{DEFAULT_TEMPLATE_PROPERTY}"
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
	"""Runs from `apply.apply_purchasing`. Returns what it did; once the site default is set, it does nothing."""
	if frappe.db.get_default(TEMPLATE_MADE):
		return []
	done = []
	if not frappe.db.exists(EMAIL_TEMPLATE, TEMPLATE_NAME):
		frappe.get_doc(
			{
				"doctype": EMAIL_TEMPLATE,
				"name": TEMPLATE_NAME,
				"reference_doctype": PURCHASE_ORDER,
				"subject": SUBJECT,
				"response": RESPONSE,
			}
		).insert()
		done.append(f"made {TEMPLATE_NAME}")
	# A Property Setter that is there is the user's choice from Customize Form: it stays.
	if not frappe.db.exists(PROPERTY_SETTER, SETTER_NAME):
		frappe.get_doc(
			{
				"doctype": PROPERTY_SETTER,
				"doctype_or_field": "DocType",
				"doc_type": PURCHASE_ORDER,
				"property": DEFAULT_TEMPLATE_PROPERTY,
				"property_type": "Data",
				"value": TEMPLATE_NAME,
			}
		).insert()
		done.append(f"set {PURCHASE_ORDER} {DEFAULT_TEMPLATE_PROPERTY}")
	frappe.db.set_default(TEMPLATE_MADE, "1")
	return done
