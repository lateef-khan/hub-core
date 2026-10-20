# License: MIT
"""The coverage a sale makes, and the coverage a return or a cancel voids.

- A Delivery Note makes the standard coverage of each serial it delivers whose Item has a warranty period,
  when the setting "Warranty Starts On" is Delivery date. A Sales Invoice that updates stock does the same,
  and a Sales Invoice that does not makes it for the serials of its Delivery Notes when the setting is
  Invoice date. With Invoice date, a Delivery Note made from an invoice billed before it makes the coverage
  of those lines, from that invoice's posting date. The start date is the posting date of the document that
  makes it, unless a company app answers the start date hook (`start_date.py`).
- A Sales Invoice line for a plan Item (`is_warranty_plan`) makes a plan coverage of the unit named in the
  line's `covers_serial_no`, or of the one unit on the invoice. With no unit it is a draft for a person to
  finish. One plan line covers one unit: sell two plans as two lines.
- A sales return (a Delivery Note return, or a Sales Invoice return that updates stock) voids every coverage
  of the units it takes back. A credit note for a plan line voids that plan of the unit the line covers. A
  second owner of a unit that was not returned keeps the coverage: it follows the serial.
- Cancelling a document voids the coverage it made. A draft it made stays, but can no longer be submitted;
  nor can the draft of a plan a credit note refunded (`ended_source`).
"""

import frappe
from erpnext.stock.serial_batch_bundle import get_serial_nos
from frappe import _
from frappe.utils import cint, getdate

from hub_erp.service import coverage, rule
from hub_erp.service.settings import DELIVERY_DATE, INVOICE_DATE, warranty_starts_on
from hub_erp.service.start_date import PLAN, STANDARD, start_date_for

WARRANTY_COVERAGE = "Warranty Coverage"
DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"
SALES_INVOICE_ITEM = "Sales Invoice Item"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
PACKED_ITEM = "Packed Item"


def on_delivery_note_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Delivery Note."""
	if doc.is_return:
		_void_returned_units(doc)
	elif warranty_starts_on() == DELIVERY_DATE:
		_register_standard(doc, _delivered_units(doc))
	else:
		for invoice, units in _invoiced_units(doc).items():
			posted = frappe.db.get_value(SALES_INVOICE, invoice, "posting_date")
			_register_standard(doc, units, getdate(posted))


def on_sales_invoice_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Sales Invoice."""
	if doc.is_return:
		if doc.update_stock:
			_void_returned_units(doc)
		_void_refunded_plans(doc)
		return
	if doc.update_stock:
		_register_standard(doc, _delivered_units(doc))
	elif warranty_starts_on() == INVOICE_DATE:
		_register_standard(doc, _billed_units(doc))
	_register_plans(doc)


def on_cancel(doc, method=None) -> None:
	"""The `on_cancel` hook of Delivery Note and Sales Invoice: the coverage the document made is void."""
	coverage.void_by_source(
		doc.doctype, doc.name, _("{0} {1} was cancelled").format(_(doc.doctype), doc.name)
	)


def ended_source(source_doctype, source_name, source_detail, coverage_item) -> str | None:
	"""Why a coverage made by a sale may no longer be submitted: the sale was cancelled, or a credit note
	refunded the plan line that made it (`source_detail`). None: it may be."""
	if source_doctype not in (DELIVERY_NOTE, SALES_INVOICE) or not source_name:
		return None
	if frappe.db.get_value(source_doctype, source_name, "docstatus") == 2:
		return _("{0} {1} was cancelled.").format(_(source_doctype), source_name)
	if source_doctype != SALES_INVOICE or not source_detail:
		return None
	if not coverage.item_values(coverage_item).is_warranty_plan:
		return None
	refunds = frappe.get_all(
		SALES_INVOICE_ITEM,
		filters={"parenttype": SALES_INVOICE, "sales_invoice_item": source_detail, "docstatus": 1},
		pluck="parent",
	)
	if not refunds:
		return None
	return _("its plan line for {0} on {1} {2} was refunded on {1} {3}.").format(
		coverage_item, _(SALES_INVOICE), source_name, refunds[0]
	)


def _units(rows) -> list[tuple[str, str, str]]:
	"""The (item code, serial no, line) of every unit in the bundles of `rows`. The line of a Packed Item is
	the line of its Product Bundle."""
	return [
		(row.item_code, serial_no, row.get("parent_detail_docname") or row.get("name"))
		for row in rows
		for serial_no in get_serial_nos(row.get("serial_and_batch_bundle"))
	]


def _delivered_units(doc) -> list[tuple[str, str, str]]:
	"""The units a Delivery Note, or a Sales Invoice that updates stock, delivers. The parts of a Product
	Bundle are on its Packed Items."""
	return _units(doc.get("items") or []) + _units(doc.get("packed_items") or [])


def _invoiced_units(doc) -> dict[str, list[tuple[str, str, str]]]:
	"""The units a Delivery Note delivers on lines made from a Sales Invoice billed before it, by invoice."""
	by_invoice: dict[str, list[tuple[str, str, str]]] = {}
	for row in doc.get("items") or []:
		invoice = row.get("against_sales_invoice")
		if not invoice:
			continue
		packed = [
			item for item in doc.get("packed_items") or [] if item.get("parent_detail_docname") == row.name
		]
		by_invoice.setdefault(invoice, []).extend(_units([row]) + _units(packed))
	return by_invoice


def _billed_units(doc, limited: bool = True) -> list[tuple[str, str, str]]:
	"""The units a Sales Invoice that does not update stock bills: those of the Delivery Note lines it bills.

	A line billed for part of a Delivery Note line takes that many units, first the ones with no standard
	coverage yet, so the next invoice takes the rest. `limited` off takes every unit of the line. The line of
	each unit is the invoice's own line."""
	units = []
	for row in doc.get("items") or []:
		if not row.get("dn_detail"):
			continue
		line = frappe.db.get_value(
			DELIVERY_NOTE_ITEM, row.dn_detail, ["item_code", "serial_and_batch_bundle"], as_dict=True
		)
		if line is None:
			continue
		line_units = sorted(_units([line]), key=lambda unit: _has_standard(unit[0], unit[1]))
		line_units = line_units[: cint(row.get("stock_qty") or row.qty)] if limited else line_units
		line_units += _units(
			frappe.get_all(
				PACKED_ITEM,
				filters={"parenttype": DELIVERY_NOTE, "parent_detail_docname": row.dn_detail},
				fields=["item_code", "serial_and_batch_bundle"],
			)
		)
		units += [(item_code, serial_no, row.name) for item_code, serial_no, _line in line_units]
	return units


def _has_standard(item_code: str, serial_no: str) -> bool:
	return bool(
		frappe.db.exists(
			WARRANTY_COVERAGE, {"serial_no": serial_no, "coverage_item": item_code, "docstatus": 1}
		)
	)


def _register_standard(doc, units: list[tuple[str, str, str]], start=None) -> None:
	for item_code, serial_no, source_detail in units:
		item = coverage.item_values(item_code)
		if item.is_warranty_plan or not rule.periods_of(item).any:
			continue
		made_here = {
			"serial_no": serial_no,
			"coverage_item": item_code,
			"source_doctype": doc.doctype,
			"source_name": doc.name,
			"docstatus": 1,
		}
		if frappe.db.exists(WARRANTY_COVERAGE, made_here):
			continue
		coverage.register(
			coverage_item=item_code,
			serial_no=serial_no,
			customer=doc.customer,
			start_date=start_date_for(
				serial_no=serial_no,
				item_code=item_code,
				kind=STANDARD,
				voucher_doctype=doc.doctype,
				voucher_name=doc.name,
				default=start or getdate(doc.posting_date),
			),
			source_doctype=doc.doctype,
			source_name=doc.name,
			source_detail=source_detail,
		)


def _register_plans(doc) -> None:
	sole_unit = None
	units = {unit[1] for unit in _delivered_units(doc) + _billed_units(doc, limited=False)}
	if len(units) == 1:
		sole_unit = next(iter(units))
	for row in _plan_rows(doc):
		if not rule.periods_of(coverage.item_values(row.item_code)).any:
			continue
		serial_no = row.get("covers_serial_no") or sole_unit
		start = getdate(doc.posting_date)
		if serial_no:
			start = start_date_for(
				serial_no=serial_no,
				item_code=row.item_code,
				kind=PLAN,
				voucher_doctype=doc.doctype,
				voucher_name=doc.name,
				default=coverage.standard_start(serial_no) or start,
			)
		coverage.register(
			coverage_item=row.item_code,
			serial_no=serial_no,
			customer=doc.customer,
			start_date=start,
			source_doctype=doc.doctype,
			source_name=doc.name,
			source_detail=row.name,
			submit=bool(serial_no),
		)


def _void_returned_units(doc) -> None:
	reason = _("Returned on {0} {1}").format(_(doc.doctype), doc.name)
	for unit in _delivered_units(doc):
		coverage.void_serial(unit[1], reason)


def _void_refunded_plans(doc) -> None:
	if not doc.return_against:
		return
	reason = _("Refunded on {0} {1}").format(_(doc.doctype), doc.name)
	for row in _plan_rows(doc):
		coverage.void_by_source(
			doc.doctype,
			doc.return_against,
			reason,
			coverage_item=row.item_code,
			serial_no=row.get("covers_serial_no"),
			source_detail=row.get("sales_invoice_item"),
		)


def _plan_rows(doc) -> list:
	"""The lines of plan Items. A line with no Item (free text) is not one."""
	return [
		row
		for row in doc.get("items") or []
		if row.get("item_code") and coverage.item_values(row.item_code).is_warranty_plan
	]
