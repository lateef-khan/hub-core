# License: MIT
"""A Sales Order, a Sales Invoice and the tax service (hooks.py).

An order or invoice the service could not price (Tax not checked) cannot be submitted: its tax would be wrong in the
books, or in what the customer pays.

With "Report sales to the tax service" on, a submitted invoice is committed under its name, a credit note is
refunded against the invoice it gives back, and a cancelled one is voided. A failed call stops the submit or the
cancel. The call is made before the other hooks of the submit or the cancel, but it cannot be undone with them: when a
later hook or the database stops the submit, the service keeps the sale (a second submit changes it, as the provider
records under the same code), and when one stops the cancel, the sale stays void in the service while the invoice
stays submitted in ERPNext. An invoice with no row on the Tax Account, or for a customer exempt from sales tax, is not
reported: the Tax Account is the switch, and an exempt sale makes no call. With it off, which is the default, the
service is only asked for estimates.
"""

import frappe
from frappe import _

from hub_erp.tax_service.estimate import NOT_CHECKED
from hub_erp.tax_service.registry import build_provider
from hub_erp.tax_service.settings import TaxServiceSettings, read_settings
from hub_erp.tax_service.tax_call import prepare_call
from hub_erp.tax_service.tax_rows import is_exempt, rows_on
from hub_erp.tax_service.types.tax_service_error import TaxServiceError


def check_submit(doc, method=None) -> None:
	"""The `before_submit` hook of Sales Order and Sales Invoice."""
	settings = read_settings(doc.get("company"))

	if settings.enabled and doc.get(NOT_CHECKED) and rows_on(doc, settings.tax_account):
		frappe.throw(
			_(
				"The tax of this {0} was not checked. Save it again when the tax service answers (a submitted Sales Order: use Update Items again), then submit."
			).format(_(doc.doctype))
		)


def report_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Sales Invoice."""
	settings = read_settings(doc.get("company"))
	if not is_reported(doc, settings):
		return

	try:
		provider, request = prepare_call(doc, settings)

		if doc.get("is_return"):
			provider.refund(request)
		else:
			provider.commit(request)
	except TaxServiceError as error:
		frappe.throw(_("The sale was not reported to the tax service: {0}").format(error))


def report_cancel(doc, method=None) -> None:
	"""The `on_cancel` hook of Sales Invoice."""
	settings = read_settings(doc.get("company"))
	if not is_reported(doc, settings):
		return

	try:
		build_provider(settings.provider, settings.credentials).void(doc.name, bool(doc.get("is_return")))
	except TaxServiceError as error:
		frappe.throw(_("The sale was not taken back from the tax service: {0}").format(error))


def is_reported(doc, settings: TaxServiceSettings) -> bool:
	return bool(
		settings.enabled
		and settings.report_sales
		and rows_on(doc, settings.tax_account)
		and not is_exempt(doc)
	)
