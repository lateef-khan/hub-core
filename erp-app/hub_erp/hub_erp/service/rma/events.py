# License: MIT
"""What the documents an RMA makes tell its lines (the `doc_events` of hooks.py).

A button on the RMA (`actions.py`) makes the document of a line as a draft and writes its name on the line:
the receipt (`receipt_doctype`, `receipt_name`), the replacement order (`sales_order`), the claim
(`warranty_claim`) or the return to the supplier (`supplier_return`). When a person submits or cancels that
document, the hook below tells the line, and the RMA works out its status again.

- A return Delivery Note, a return Sales Invoice that updates stock, or a Stock Entry that was the line's receipt
  sets `received_qty` and `received_on` when it is submitted.
- A return Sales Invoice sets the line's `credit_note`: the one a button made, or the one the ERP makes when a
  return Delivery Note is submitted with Issue Credit Note (it is found through the Delivery Note). A credit
  note that returns no unit voids the coverage of the unit, as a return that takes it back does.
- The credit note the ERP makes from a return Delivery Note takes the Delivery Note's `rma`.
- A Delivery Note that delivers the order row a line's replacement button made sets `returned_on`,
  `replacement_serial_no` and `delivery_note`, and takes the coverage of the old unit over to the new one
  (`coverage.move`).
- A Warranty Claim saved by anyone works the status out again, since a Repair line is done only when its claim
  is Closed.
- Cancelling or deleting any of these documents makes the line forget it (`forget`).
- A Sales Invoice that updates stock cannot deliver a replacement order row (`check_sales_invoice`): a replacement
  goes out on a Delivery Note, whose hook moves the coverage.
"""

import frappe
from erpnext.stock.serial_batch_bundle import get_serial_nos
from frappe import _

from hub_erp.service import coverage
from hub_erp.service.rma import lines, rule

DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"
STOCK_ENTRY = "Stock Entry"
PURCHASE_RECEIPT = "Purchase Receipt"
BLANK_RECEIPT = {"receipt_doctype": None, "receipt_name": None, "received_qty": 0, "received_on": None}
BLANK_REPLACEMENT = {"returned_on": None, "replacement_serial_no": None, "delivery_note": None}


def on_delivery_note_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Delivery Note. It runs before `sales.on_delivery_note_submit`, so a replacement
	unit has the old unit's coverage by the time the sale looks for a standard coverage to make, and does not
	make a second one."""
	if doc.is_return:
		_received(doc)
		_credit_note_remembers_rma(doc)
	else:
		_replacement_delivered(doc)


def check_sales_invoice(doc, method=None) -> None:
	"""The `validate` hook of Sales Invoice: a row that delivers an RMA replacement order row is refused."""
	if not doc.update_stock or doc.is_return:
		return
	rows = {row.so_detail: row.idx for row in doc.get("items") or [] if row.get("so_detail")}
	if not rows:
		return
	for line in lines.lines_where(sales_order_item=("in", list(rows))):
		frappe.throw(
			_("Row {0}: Deliver an RMA replacement on a Delivery Note ({1}).").format(
				rows[line.sales_order_item], line.parent
			)
		)


def on_sales_invoice_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Sales Invoice."""
	if not doc.is_return:
		return
	if doc.update_stock:
		_received(doc)
	delivery_notes = {row.get("delivery_note") for row in doc.get("items") or [] if row.get("delivery_note")}
	for line in lines.lines_where(
		credit_note=("is", "not set"), receipt_doctype=SALES_INVOICE, receipt_name=doc.name
	):
		_credit_noted(line, doc)
	for line in lines.lines_where(
		credit_note=("is", "not set"),
		receipt_doctype=DELIVERY_NOTE,
		receipt_name=("in", list(delivery_notes) or [""]),
	):
		_credit_noted(line, doc)


def on_stock_entry_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Stock Entry."""
	_received(doc)


def forget(doc, method=None) -> None:
	"""The `on_cancel` and `on_trash` hook of every document an RMA line points at: the line forgets it, so its
	button can make the document again. Cancelling the Delivery Note of a replacement voids the coverage the new
	unit took over (`sales.on_cancel`) and does not give the old unit its coverage back: both units have none.
	When the order row is delivered again, the new unit takes the end dates of the coverage the first move
	voided (`coverage.move`)."""
	note = _("{0} {1} was cancelled or deleted.").format(_(doc.doctype), doc.name)
	for line in lines.lines_where(receipt_doctype=doc.doctype, receipt_name=doc.name):
		lines.record(line, BLANK_RECEIPT, note)
	for field in ("credit_note", "sales_order", "warranty_claim", "supplier_return"):
		for line in lines.lines_where(**{field: doc.name}):
			lines.record(line, {field: None}, note)
	if doc.doctype == DELIVERY_NOTE:
		for line in lines.lines_where(delivery_note=doc.name):
			lines.record(line, BLANK_REPLACEMENT, note)


def on_claim_update(doc, method=None) -> None:
	"""The `on_update` hook of Warranty Claim: a Closed claim can finish its Repair line."""
	for line in lines.lines_where(warranty_claim=doc.name):
		lines.refresh(line.parent)


def _received(doc) -> None:
	"""The document was a line's receipt: the unit came in on its posting date."""
	for line in lines.lines_where(receipt_doctype=doc.doctype, receipt_name=doc.name):
		values = {"received_qty": line.qty, "received_on": doc.get("posting_date")}
		lines.record(line, values, _("{0} {1} received the unit.").format(_(doc.doctype), doc.name))


def _credit_note_remembers_rma(doc) -> None:
	"""The credit note the ERP makes from a return Delivery Note with Issue Credit Note does not copy `rma`
	(`no_copy`), so it takes the RMA of the Delivery Note here, after the ERP submitted it."""
	if not doc.get("rma") or not doc.get("issue_credit_note"):
		return
	for name in frappe.get_all(
		SALES_INVOICE,
		filters=[
			[SALES_INVOICE, "is_return", "=", 1],
			[SALES_INVOICE, "docstatus", "=", 1],
			[SALES_INVOICE, "rma", "is", "not set"],
			["Sales Invoice Item", "delivery_note", "=", doc.name],
		],
		pluck="name",
		distinct=True,
	):
		frappe.db.set_value(SALES_INVOICE, name, "rma", doc.rma)


def _credit_noted(line, invoice) -> None:
	lines.record(
		line, {"credit_note": invoice.name}, _("Credit note {0} was submitted.").format(invoice.name)
	)
	if line.serial_no and lines.outcome_of(line) == rule.REFUND and not invoice.update_stock:
		coverage.void_serial(line.serial_no, _("Refunded on credit note {0}").format(invoice.name))


def _replacement_delivered(doc) -> None:
	"""A Delivery Note that delivers the order row a line's replacement button made sends the new unit out: the
	line is done, and the new unit takes over the old one's coverage."""
	rows = {row.so_detail: row for row in doc.get("items") or [] if row.get("so_detail")}
	if not rows:
		return
	for line in lines.lines_where(sales_order_item=("in", list(rows)), returned_on=("is", "not set")):
		new_unit = next(
			iter(get_serial_nos(rows[line.sales_order_item].get("serial_and_batch_bundle"))), None
		)
		values = {
			"returned_on": doc.posting_date,
			"replacement_serial_no": new_unit,
			"delivery_note": doc.name,
		}
		lines.record(line, values, _("{0} {1} delivered the replacement.").format(_(doc.doctype), doc.name))
		if line.serial_no and new_unit:
			coverage.move(
				line.serial_no,
				new_unit,
				_("Replaced under {0}").format(line.parent),
				source_doctype=doc.doctype,
				source_name=doc.name,
			)
