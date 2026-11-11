# License: MIT
"""A payment link for a document the tax service could not price (hooks.py).

A Sales Order or Sales Invoice with "Tax not checked" ticked has an unchecked tax in its tax row (the last good
one, or none on a new document), so a customer who paid its link could pay the wrong amount. The `validate` hook of
Payment Request refuses the request, whichever way it is made (Desk, the shop's Pay button, a guest's order link). Save
the document again when the tax service answers (a submitted Sales Order: use Update Items again).
"""

import frappe
from frappe import _

from hub_erp.tax_service.custom_fields import SALES_DOCUMENTS
from hub_erp.tax_service.estimate import NOT_CHECKED
from hub_erp.tax_service.settings import read_settings


def check_payment_request(doc, method=None) -> None:
	"""The `validate` hook of Payment Request."""
	if doc.get("reference_doctype") not in SALES_DOCUMENTS:
		return

	# Whether the service is on depends on the company of the document the link is for.
	fields = frappe.db.get_value(doc.reference_doctype, doc.reference_name, [NOT_CHECKED, "company"])
	marked, company = fields or (0, None)

	if marked and read_settings(company).enabled:
		frappe.throw(
			_(
				"The tax of {0} {1} was not checked, so it cannot be paid by link yet. Save it again when the tax service answers (a submitted Sales Order: use Update Items again)."
			).format(_(doc.reference_doctype), doc.reference_name)
		)
