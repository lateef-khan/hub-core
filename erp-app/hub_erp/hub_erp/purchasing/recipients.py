# License: MIT
"""Who "Send to supplier" mails: the PO's own contact, and the supplier's Contacts marked To or CC.

ERPNext's Contacts hold the supplier's people. This app adds one field to Contact, `purchase_order_email`
(blank, To or CC), and a Contact linked to the PO's supplier with it set is a recipient. The To list is the
email of the PO's own Contact (`contact_email`, from its `contact_person`) and of every Contact marked To;
the CC list is every Contact marked CC. An address is listed once, and one in To is never also in CC.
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
	return collect_recipients(
		po.contact_email,
		[(contact.email_id, contact.get(FIELD)) for contact in contacts],
	)


def collect_recipients(
	po_contact_email: str | None, contacts: list[tuple[str | None, str | None]]
) -> Recipients:
	"""`contacts` holds each linked Contact's email and its `purchase_order_email`. A Contact with no email is skipped."""
	to = _addresses(po_contact_email)
	cc = []
	for email, mark in contacts:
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
	"""The addresses in `text`. Frappe's `split_emails` splits on commas only and reads a new line as a space."""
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
