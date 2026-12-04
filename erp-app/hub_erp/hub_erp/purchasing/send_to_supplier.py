# License: MIT
"""The "Send to supplier" button of a draft Purchase Order.

It builds the PO's Excel (po_excel.py), attaches it to the PO, and emails it to the supplier's Contacts
marked To, with the ones marked CC, and to the PO's own Contact as To unless that Contact is marked CC
(recipients.py). The subject and body come from the Default Email Template of Purchase
Order (Customize Form), rendered against the PO by the framework (email_template.py makes the starting one). The
sender is Buying Settings' `fixed_email` account; without one, the framework picks the outgoing account. Then it
stamps the PO's read-only fields `sent_to_supplier_on` and `sent_to_supplier_by`. A sent PO is still a
draft, and a second send is allowed: it sends again and stamps again. The Excel has no prices.
"""

import frappe
from frappe.core.doctype.communication.email import make
from frappe.email.doctype.email_template.email_template import get_email_template
from frappe.utils import getdate, now_datetime

from hub_erp.purchasing.po_excel import BLANK_TEMPLATE, build_po_excel
from hub_erp.purchasing.recipients import supplier_recipients
from hub_erp.purchasing.types.po_sheet import PoLine, PoSheet
from hub_erp.purchasing.types.send_error import SendError

PURCHASE_ORDER = "Purchase Order"
BUYING_SETTINGS = "Buying Settings"
TEMPLATE_SETTING = "po_excel_template"
SENDER_SETTING = "fixed_email"
# The Item Supplier field Hub ERP's supplier part numbers add. Without it the column stays empty.
PART_NAME_FIELD = "supplier_part_name"


@frappe.whitelist(methods=["POST"])
def send_to_supplier(purchase_order: str) -> dict[str, str]:
	"""Emails a draft PO's Excel to its supplier and stamps the PO as sent. The user must be able to write the PO."""
	po = frappe.get_doc(PURCHASE_ORDER, purchase_order)
	po.check_permission("write")
	try:
		return _send(po)
	except SendError as error:
		frappe.throw(str(error))


def _send(po) -> dict[str, str]:
	if po.docstatus != 0:
		raise SendError(frappe._("Only a draft Purchase Order can be sent to the supplier."))
	recipients = supplier_recipients(po)
	if not recipients.to:
		raise SendError(
			frappe._(
				"Nobody to send Purchase Order {0} to. Set the PO's Supplier Contact to one not marked CC, or mark a Contact of supplier {1} as To in its 'Purchase Order email'."
			).format(po.name, po.supplier)
		)
	email_template = frappe.get_meta(PURCHASE_ORDER).default_email_template
	if not email_template:
		raise SendError(
			frappe._(
				"Purchase Order has no Default Email Template. Choose one in Customize Form > Purchase Order > Default Email Template, then send again."
			)
		)
	sender = _sender()
	email = get_email_template(email_template, po.as_dict(), sender)
	excel = build_po_excel(_read_template(), build_sheet(po, _part_names(po)))
	# A File insert, not `frappe.utils.file_manager.save_file`: that one calls a `write_file` hook the old way, and the
	# S3 app's hook takes only the File, so it fails for every new workbook.
	attachment = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{po.name}.xlsx",
			"attached_to_doctype": PURCHASE_ORDER,
			"attached_to_name": po.name,
			"content": excel,
			"is_private": 1,
		}
	)
	attachment.insert(ignore_permissions=True)
	make(
		doctype=PURCHASE_ORDER,
		name=po.name,
		subject=email["subject"],
		content=email["message"],
		recipients=", ".join(recipients.to),
		cc=", ".join(recipients.cc),
		sender=sender,
		attachments=[attachment.name],
		send_email=True,
		email_template=email_template,
		raw_html=bool(email["use_html"]),
	)
	sent = {"sent_to_supplier_on": now_datetime(), "sent_to_supplier_by": frappe.session.user}
	# A new `modified`, so a form opened before the send must reload before it can save over the stamp.
	po.db_set(sent)
	return {key: str(value) for key, value in sent.items()}


def build_sheet(po, part_names: dict[str, str]) -> PoSheet:
	"""What the supplier's Excel says about `po`. `part_names` is the supplier's name for each item code."""
	return PoSheet(
		po=po.name,
		po_date=getdate(po.transaction_date) if po.transaction_date else None,
		supplier=po.supplier_name or po.supplier,
		lines=tuple(
			PoLine(
				item_code=row.item_code,
				supplier_part_no=row.supplier_part_no or "",
				supplier_part_name=part_names.get(row.item_code, ""),
				item_name=row.item_name or "",
				qty=row.qty,
				uom=row.uom or "",
				required_by=_required_by(row, po),
			)
			for row in po.items
		),
	)


def _required_by(row, po):
	required_by = row.schedule_date or po.schedule_date
	return getdate(required_by) if required_by else None


def _part_names(po) -> dict[str, str]:
	"""The supplier's name for each item, from Item Supplier. Empty without the `supplier_part_name` field."""
	if not frappe.get_meta("Item Supplier").has_field(PART_NAME_FIELD):
		return {}
	rows = frappe.get_all(
		"Item Supplier",
		filters={
			"parenttype": "Item",
			"parent": ["in", [row.item_code for row in po.items]],
			"supplier": po.supplier,
		},
		fields=["parent", PART_NAME_FIELD],
	)
	return {row.parent: row.get(PART_NAME_FIELD) for row in rows if row.get(PART_NAME_FIELD)}


def _read_template() -> bytes:
	"""The Excel of Buying Settings `po_excel_template`, or the blank one hub_erp ships."""
	file_url = frappe.db.get_single_value(BUYING_SETTINGS, TEMPLATE_SETTING)
	if not file_url:
		return BLANK_TEMPLATE.read_bytes()
	file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		raise SendError(
			frappe._("The PO Excel template in Buying Settings is not on this site. Upload it again.")
		)
	return frappe.get_doc("File", file_name).get_content()


def _sender() -> str | None:
	"""The email address of Buying Settings' fixed outgoing account. None: the framework picks the account."""
	account = frappe.db.get_single_value(BUYING_SETTINGS, SENDER_SETTING)
	return frappe.db.get_value("Email Account", account, "email_id") if account else None
