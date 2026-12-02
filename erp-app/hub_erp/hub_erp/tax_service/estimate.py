# License: MIT
"""The `validate` hook of Quotation, Sales Order and Sales Invoice, and the `before_update_after_submit` hook of Sales
Order (hooks.py).

Tax Service Settings has a row for each company, with that company's Tax Account (a company with no row, or with its
row off, is left to the ERP's own taxes). The ERP's Tax Rule and Sales Taxes and Charges Template put a tax row on
that account (or leave it out); when the row is there, this asks the provider for the tax and writes the amount into
the row as an Actual charge. The ERP then works out the totals and the General Ledger entries as it does for any tax
row. No field is added to the tax templates: the Tax Account of the document's company is the switch.

A credit note is asked about its own lines, so it gives back the tax of what is returned (an Actual row copied from
the invoice would give back all of it). A submitted Sales Order is asked again when the ERP's "Update Items" saves it.

A document that cannot be priced (the service is down, or it has no shipping address) is saved with "Tax not checked"
ticked. The row keeps the tax of the last good save (a new document has none yet). A Quotation can wait; a Sales Order
and a Sales Invoice cannot be submitted (reporting.py), and their payment link is refused (payment_gate.py).
"""

import frappe
from frappe import _

from hub_erp.tax_service.settings import read_settings
from hub_erp.tax_service.tax_call import prepare_call
from hub_erp.tax_service.tax_rows import is_exempt, taxed_rows
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

TAX_ROW_DESCRIPTION = "Sales tax"
NOT_CHECKED = "tax_not_checked"


def set_tax(doc, method=None) -> None:
	settings = read_settings(doc.get("company"))

	rows = taxed_rows(doc, settings)
	if not rows:
		# A mark from an earlier save is about a row that is gone now. With the service off, the mark stays as it is.
		if settings.enabled:
			doc.set(NOT_CHECKED, 0)
		return

	if is_exempt(doc):
		write_tax(doc, rows, 0.0)
		return

	try:
		provider, request = prepare_call(doc, settings)
		answer = provider.estimate(request)
	except TaxServiceError as error:
		write_tax(doc, rows, None, checked=False)
		frappe.msgprint(
			_("The tax was not checked: {0}").format(error), title=_("Tax not checked"), indicator="orange"
		)
		return

	write_tax(doc, rows, answer.total_tax)


def update_tax(doc, method=None) -> None:
	"""The `before_update_after_submit` hook of Sales Order. "Update Items" changes the lines of a submitted order and
	saves it without `validate`, with the framework's check of fields changed after submit turned off, so it is the one save
	of a submitted order that may write a new tax. It asks again when the lines changed or the order is marked, so
	Update Items with the same lines clears the mark once the service answers. Any other save asks nothing."""
	if not doc.flags.get("ignore_validate_update_after_submit"):
		return

	before = doc.get_doc_before_save()
	if before and lines_of(before) == lines_of(doc) and not doc.get(NOT_CHECKED):
		return

	set_tax(doc)


def lines_of(doc) -> list:
	return [(row.item_code, row.get("qty"), row.get("net_amount")) for row in doc.get("items")]


def write_tax(doc, rows: list, amount: float | None, checked: bool = True) -> None:
	"""Puts `amount` in the first row on the Tax Account (the others, if any, get none), then lets the ERP work out
	the totals and the payment schedule. With no `amount` the rows keep what they hold."""
	for position, row in enumerate(rows):
		row.charge_type = "Actual"
		row.description = row.get("description") or TAX_ROW_DESCRIPTION
		if amount is not None:
			row.tax_amount = amount if position == 0 else 0.0

	doc.set(NOT_CHECKED, 0 if checked else 1)

	doc.run_method("calculate_taxes_and_totals")
	doc.run_method("validate_all_documents_schedule")
