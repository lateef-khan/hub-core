# License: MIT
"""The custom fields of the purchasing pieces, made on every install and migrate of hub_erp (`hooks.py`).

- Supplier `po_email_to` and `po_email_cc`: who "Send to supplier" mails (recipients.py).
- Purchase Order `sent_to_supplier_on` and `sent_to_supplier_by`: set by "Send to supplier"
  (send_to_supplier.py). A draft PO that has them is "Sent"; one that has not is "Draft".
- Buying Settings `po_excel_template` (Attach), in the "Purchasing" section: the Excel layout "Send to
  supplier" fills. Empty: the blank template hub_erp ships (po_excel.py).
- Buying Settings `po_email_template` (Link Email Template), after it: the subject and body of the email.
  email_template.py makes the starting template and fills this in.

No native field is changed, hidden or made read-only. Each Custom Field is a document, made once and
saved again only when a value differs (`ensure_document`).
"""

import frappe

from hub_erp.shared.ensure_document import ensure_document

CUSTOM_FIELD = "Custom Field"
BUYING_SETTINGS = "Buying Settings"
# The section of Buying Settings every purchasing setting of hub_erp goes in. Another hub_erp piece
# declares it too, with these same values, so each saves nothing when the other made it first.
PURCHASING_SECTION = "hub_erp_purchasing_section"
BLANK_TEMPLATE_URL = "/assets/hub_erp/files/po_excel_blank.xlsx"


def apply_purchasing_fields() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns the Custom Fields it made or changed."""
	changed = []
	for values in purchasing_fields():
		name = f"{values['dt']}-{values['fieldname']}"
		if ensure_document(CUSTOM_FIELD, name, values):
			changed.append(name)
	return changed


def purchasing_fields() -> list[dict]:
	"""Every Custom Field, in the order each can go after the one before it."""
	return [
		{
			"dt": "Supplier",
			"fieldname": "po_email_to",
			"label": "PO email To",
			"fieldtype": "Small Text",
			"insert_after": "prevent_pos",
			"description": 'Where "Send to supplier" mails a Purchase Order. Addresses separated by commas or new lines.',
		},
		{
			"dt": "Supplier",
			"fieldname": "po_email_cc",
			"label": "PO email CC",
			"fieldtype": "Small Text",
			"insert_after": "po_email_to",
			"description": "Copied on the same email. Addresses separated by commas or new lines.",
		},
		{
			"dt": "Purchase Order",
			"fieldname": "sent_to_supplier_on",
			"label": "Sent to supplier on",
			"fieldtype": "Datetime",
			"insert_after": "order_confirmation_date",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "eval:doc.sent_to_supplier_on",
		},
		{
			"dt": "Purchase Order",
			"fieldname": "sent_to_supplier_by",
			"label": "Sent to supplier by",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "sent_to_supplier_on",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "eval:doc.sent_to_supplier_on",
		},
		{
			"dt": BUYING_SETTINGS,
			"fieldname": PURCHASING_SECTION,
			"label": "Purchasing",
			"fieldtype": "Section Break",
			"insert_after": _last_native_field(BUYING_SETTINGS),
		},
		{
			"dt": BUYING_SETTINGS,
			"fieldname": "po_excel_template",
			"label": "PO Excel template",
			"fieldtype": "Attach",
			"insert_after": PURCHASING_SECTION,
			"description": (
				'The .xlsx that "Send to supplier" fills with the PO lines: one header row, matched by header '
				f"text. Empty: the blank template ({BLANK_TEMPLATE_URL})."
			),
		},
		{
			"dt": BUYING_SETTINGS,
			"fieldname": "po_email_template",
			"label": "PO email template",
			"fieldtype": "Link",
			"options": "Email Template",
			"insert_after": "po_excel_template",
			"description": (
				'The Email Template that "Send to supplier" renders against the Purchase Order for the '
				"email's subject and body. Jinja can use the PO's fields, such as {{ name }} and {{ supplier_name }}."
			),
		},
	]


def _last_native_field(doctype: str) -> str:
	"""The fieldname of the last field ERPNext itself defines on `doctype`. Custom Fields are not in DocField."""
	return frappe.db.get_value("DocField", {"parent": doctype}, "fieldname", order_by="idx desc")
