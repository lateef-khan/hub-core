# License: MIT
"""What the documents an RMA makes tell its lines (the `doc_events` of hooks.py).

A button on the RMA (`actions.py`) makes the document of a line as a draft and writes its name on the line:
the receipt (`receipt_doctype`, `receipt_name`), the replacement order (`sales_order`), the claim
(`warranty_claim`) or the return to the supplier (`supplier_return`). When a person submits or cancels that
document, the hook below tells the line, and the RMA works out its status again.

- A return Delivery Note, a return Sales Invoice that updates stock, or a Stock Entry that was the line's receipt
  sets `received_qty` and `received_on` when it is submitted.
- A return Sales Invoice sets the line's `credit_note`: the one a button made, or the one ERPNext makes when a
  return Delivery Note is submitted with Issue Credit Note (it is found through the Delivery Note). A credit
  note that returns no unit voids the coverage of the unit, as a return that takes it back does.
- A Delivery Note that delivers a replacement order sets `returned_on` and `replacement_serial_no`, and takes the
  coverage of the old unit over to the new one (`coverage.move`).
- A Warranty Claim saved by anyone works the status out again, since a Repair line is done only when its claim
  is Closed.
- Cancelling or deleting any of these documents makes the line forget it (`forget`).
"""

from erpnext.stock.serial_batch_bundle import get_serial_nos
from frappe import _

from hub_erp.service import coverage
from hub_erp.service.rma import lines, rule

DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"
STOCK_ENTRY = "Stock Entry"
PURCHASE_RECEIPT = "Purchase Receipt"
BLANK_RECEIPT = {"receipt_doctype": None, "receipt_name": None, "received_qty": 0, "received_on": None}
BLANK_REPLACEMENT = {"returned_on": None, "replacement_serial_no": None}


def on_delivery_note_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Delivery Note. It runs before `sales.on_delivery_note_submit`, so a replacement
	unit has the old unit's coverage by the time the sale looks for a standard coverage to make, and does not
	make a second one."""
	if doc.is_return:
		_received(doc)
	else:
		_replacement_delivered(doc)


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
	button can make the document again. The coverage a replacement took over stays moved: a cancel does not give
	the old unit its coverage back."""
	note = _("{0} {1} was cancelled or deleted.").format(_(doc.doctype), doc.name)
	for line in lines.lines_where(receipt_doctype=doc.doctype, receipt_name=doc.name):
		lines.record(line, BLANK_RECEIPT, note)
	for field in ("credit_note", "sales_order", "warranty_claim", "supplier_return"):
		for line in lines.lines_where(**{field: doc.name}):
			lines.record(line, {field: None}, note)
	serials = [serial_no for serial_no, _item_code in _units(doc)] if not doc.get("is_return") else []
	if serials:
		for line in lines.lines_where(replacement_serial_no=("in", serials)):
			lines.record(line, BLANK_REPLACEMENT, note)


def on_claim_update(doc, method=None) -> None:
	"""The `on_update` hook of Warranty Claim: a Closed claim can finish its Repair line."""
	for line in lines.lines_where(warranty_claim=doc.name):
		lines.refresh(line.parent)


def _units(doc) -> list[tuple[str, str]]:
	"""The (serial no, item code) of every unit in the bundles of the document's lines."""
	return [
		(serial_no, row.item_code)
		for row in doc.get("items") or []
		for serial_no in get_serial_nos(row.get("serial_and_batch_bundle"))
	]


def _received(doc) -> None:
	"""The document was a line's receipt: the unit came in on its posting date."""
	for line in lines.lines_where(receipt_doctype=doc.doctype, receipt_name=doc.name):
		values = {"received_qty": line.qty, "received_on": doc.get("posting_date")}
		lines.record(line, values, _("{0} {1} received the unit.").format(_(doc.doctype), doc.name))


def _credit_noted(line, invoice) -> None:
	lines.record(
		line, {"credit_note": invoice.name}, _("Credit note {0} was submitted.").format(invoice.name)
	)
	if line.serial_no and lines.outcome_of(line) == rule.REFUND and not invoice.update_stock:
		coverage.void_serial(line.serial_no, _("Refunded on credit note {0}").format(invoice.name))


def _replacement_delivered(doc) -> None:
	"""A Delivery Note that delivers a replacement order sends the new unit out: the line is done, and the new
	unit takes over the old one's coverage."""
	orders = {
		row.get("against_sales_order") for row in doc.get("items") or [] if row.get("against_sales_order")
	}
	if not orders:
		return
	delivered = [
		(row.item_code, serial_no, row.against_sales_order)
		for row in doc.get("items") or []
		for serial_no in get_serial_nos(row.get("serial_and_batch_bundle"))
		if row.get("against_sales_order") in orders
	]
	for line in lines.lines_where(sales_order=("in", list(orders)), returned_on=("is", "not set")):
		new_unit = next((unit for unit in delivered if unit[0] == line.item_code), None)
		if new_unit is not None:
			delivered.remove(new_unit)
		values = {"returned_on": doc.posting_date, "replacement_serial_no": new_unit[1] if new_unit else None}
		lines.record(line, values, _("{0} {1} delivered the replacement.").format(_(doc.doctype), doc.name))
		if line.serial_no and new_unit:
			coverage.move(
				line.serial_no,
				new_unit[1],
				_("Replaced under {0}").format(line.parent),
				source_doctype=doc.doctype,
				source_name=doc.name,
			)
