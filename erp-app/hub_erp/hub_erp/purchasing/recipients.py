# License: MIT
"""The Supplier's PO recipients: the `po_email_to` and `po_email_cc` lists "Send to supplier" mails.

Each holds addresses separated by commas or new lines. Saving the Supplier checks every address with
Frappe's own email validation. Both may be empty, so a supplier can be made before its email is known;
"Send to supplier" refuses an empty To list.
"""

from frappe.utils import split_emails, validate_email_address

RECIPIENT_FIELDS = ("po_email_to", "po_email_cc")


def split_recipients(text: str | None) -> list[str]:
	"""The addresses in `text`. Frappe's `split_emails` splits on commas only and reads a new line as a space."""
	return split_emails((text or "").replace("\r", ",").replace("\n", ","))


def validate_po_recipients(supplier, method=None) -> None:
	"""`doc_events` Supplier `validate`. Stops the save at the first address Frappe finds invalid."""
	for field in RECIPIENT_FIELDS:
		for address in split_recipients(supplier.get(field)):
			validate_email_address(address, throw=True)
