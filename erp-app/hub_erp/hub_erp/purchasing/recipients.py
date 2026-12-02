# License: MIT
"""Who "Send to supplier" mails: the PO's own contact, and the supplier's Contacts marked To or CC.

The ERP's Contacts hold the supplier's people. This app adds one field to Contact, `purchase_order_email`
(blank, To or CC), and a Contact linked to the PO's supplier with it set is a recipient. The mark wins: the
To list is every Contact marked To, and the CC list is every Contact marked CC. The email of the PO's own
Contact (`contact_email`, from its `contact_person`) is in CC when that Contact is marked CC, and in To
otherwise. An address is listed once, and one in To is never also in CC.
"""

import frappe
from frappe.utils import split_emails

from hub_erp.purchasing.types.recipients import Recipients

CONTACT = "Contact"
FIELD = "purchase_order_email"
TO = "To"
CC = "CC"


def supplier_recipients(po) -> Recipients:
	"""The To and CC lists for `po`. The To list is empty when nobody is a recipient."""
	linked = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": CONTACT, "link_doctype": "Supplier", "link_name": po.supplier},
		pluck="parent",
	)
	contacts = (
		frappe.get_all(
			CONTACT,
			filters={"name": ["in", linked], FIELD: ["in", [TO, CC]]},
			fields=["email_id", FIELD],
			order_by="creation asc",
		)
		if linked
		else []
	)
	po_contact_mark = frappe.db.get_value(CONTACT, po.contact_person, FIELD) if po.contact_person else None
	return collect_recipients(
		po.contact_email,
		po_contact_mark,
		[(contact.email_id, contact.get(FIELD)) for contact in contacts],
	)


def collect_recipients(
	po_contact_email: str | None,
	po_contact_mark: str | None,
	contacts: list[tuple[str | None, str | None]],
) -> Recipients:
	"""`contacts` holds each linked Contact's email and its `purchase_order_email`. A Contact with no email is skipped.

	The PO's own Contact email goes to CC when `po_contact_mark` is CC, and to To otherwise.
	"""
	to = []
	cc = []
	po_contact = (po_contact_email, CC if po_contact_mark == CC else TO)
	for email, mark in [po_contact, *contacts]:
		address = _addresses(email)
		if mark == TO:
			to.extend(address)
		elif mark == CC:
			cc.extend(address)
	to = _unique(to)
	in_to = {address.lower() for address in to}
	return Recipients(
		to=tuple(to), cc=tuple(address for address in _unique(cc) if address.lower() not in in_to)
	)


def _addresses(text: str | None) -> list[str]:
	"""The addresses in `text`. The framework's `split_emails` splits on commas only and reads a new line as a space."""
	return split_emails((text or "").replace("\r", ",").replace("\n", ","))


def _unique(addresses) -> list[str]:
	"""Each address once, in order. Two spellings that differ only in case are one address."""
	seen: set[str] = set()
	unique = []
	for address in addresses:
		if address.lower() not in seen:
			seen.add(address.lower())
			unique.append(address)
	return unique
