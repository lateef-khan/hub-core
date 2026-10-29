# License: MIT
"""The coverage a sale makes, and the coverage a return or a cancel voids.

- A Delivery Note makes the standard coverage of each serial it delivers whose Item has a warranty period,
  when the setting "Warranty Starts On" is Delivery date. A Sales Invoice that updates stock does the same,
  and a Sales Invoice that does not makes it for the serials of its Delivery Notes when the setting is
  Invoice date. With Invoice date, a Delivery Note made from an invoice billed before it makes the coverage
  of those lines, from that invoice's posting date. The start date is the posting date of the document that
  makes it, unless a company app answers the start date hook (`start_date.py`).
- A document to a dealer (a Customer of the dealer group, `dealers/settings.py`) makes no standard coverage: the warranty
  starts when the end customer registers the unit (`registration.py`). It writes the dealer, and the ship day when it
  moved stock, on each unit instead (`dealers/shipment.py`), where the unit has none yet. A Delivery Note to a dealer
  does so whatever the setting "Warranty Starts On" is. Cancelling or returning a document that moved stock clears the
  dealer and ship day of its units that still name its customer. Cancelling a return from a dealer writes them again, with
  the ship day of the delivery it returned. It reads those units in `before_cancel`, since ERPNext drops the bundles of a
  cancelled document in its own `on_cancel`.
- A Sales Invoice line for a plan Item (`is_warranty_plan`) makes a plan coverage of the unit named in the
  line's `covers_serial_no`, or of the one unit on the invoice. With no unit it is a draft for a person to
  finish. One plan line covers one unit: sell two plans as two lines.
- A sales return (a Delivery Note return, or a Sales Invoice return that updates stock) voids every coverage
  of the units it takes back. A credit note for a plan line voids the plan coverage that
  line made (`source_detail`), or, for a row with no invoice line, every plan of that Item on the invoice. A
  second owner of a unit that was not returned keeps the coverage: it follows the serial.
- Cancelling a document voids the coverage it made. The draft coverage it made, or that a refunded plan line
  made, is deleted (`coverage.void_by_source`).
"""

import frappe
from erpnext.stock.serial_batch_bundle import get_serial_nos
from frappe import _
from frappe.utils import cint, getdate

from hub_erp.service import coverage, rule
from hub_erp.service.dealers import shipment
from hub_erp.service.dealers.settings import is_dealer
from hub_erp.service.settings import DELIVERY_DATE, INVOICE_DATE, warranty_starts_on
from hub_erp.service.start_date import PLAN, STANDARD, start_date_for

WARRANTY_COVERAGE = "Warranty Coverage"
SERIAL_NO = "Serial No"
DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
PACKED_ITEM = "Packed Item"


def on_delivery_note_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Delivery Note."""
	if doc.is_return:
		_void_returned_units(doc)
	elif is_dealer(doc.customer):
		_record_dealer(doc, _delivered_units(doc), getdate(doc.posting_date))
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


def before_cancel(doc, method=None) -> None:
	"""The `before_cancel` hook of Delivery Note and Sales Invoice: reads the units now, because ERPNext's own `on_cancel`
	drops each line's serial and batch bundle before ours runs."""
	doc.flags["hub_erp_units"] = _delivered_units(doc) if _moved_stock(doc) else []


def on_cancel(doc, method=None) -> None:
	"""The `on_cancel` hook of Delivery Note and Sales Invoice: the coverage the document made is void."""
	coverage.void_by_source(
		doc.doctype, doc.name, _("{0} {1} was cancelled").format(_(doc.doctype), doc.name)
	)
	if not _moved_stock(doc):
		return
	units = doc.flags.get("hub_erp_units")
	if units is None:
		units = _delivered_units(doc)
	if not doc.is_return:
		_clear_dealer(doc, units)
	elif is_dealer(doc.customer):
		shipped = doc.return_against and frappe.db.get_value(doc.doctype, doc.return_against, "posting_date")
		_record_dealer(doc, units, getdate(shipped) if shipped else None)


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
	"""A unit that already has a submitted coverage from this document, or from the Delivery Note it bills (such
	as the coverage a replacement took over), gets no second one. A dealer's units get none at all."""
	if is_dealer(doc.customer):
		_record_dealer(doc, units, getdate(doc.posting_date) if _moved_stock(doc) else None)
		return
	sources = [doc.name] + [row.delivery_note for row in doc.get("items") or [] if row.get("delivery_note")]
	for item_code, serial_no, source_detail in units:
		item = coverage.item_values(item_code)
		if item.is_warranty_plan or not rule.periods_of(item).any:
			continue
		made_here = {
			"serial_no": serial_no,
			"source_doctype": ("in", (doc.doctype, DELIVERY_NOTE)),
			"source_name": ("in", sources),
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


def _moved_stock(doc) -> bool:
	return doc.doctype == DELIVERY_NOTE or bool(doc.get("update_stock"))


def _record_dealer(doc, units: list[tuple[str, str, str]], shipped_on) -> None:
	for _item_code, serial_no, _line in units:
		current = frappe.db.get_value(SERIAL_NO, serial_no, ["dealer", "shipped_on"], as_dict=True) or {}
		fill = shipment.fields_to_fill(current, doc.customer, shipped_on)
		if fill:
			frappe.db.set_value(SERIAL_NO, serial_no, fill)


def _clear_dealer(doc, units: list[tuple[str, str, str]]) -> None:
	for _item_code, serial_no, _line in units:
		current = frappe.db.get_value(SERIAL_NO, serial_no, ["dealer", "shipped_on"], as_dict=True) or {}
		clear = shipment.fields_to_clear(current, doc.customer)
		if clear:
			frappe.db.set_value(SERIAL_NO, serial_no, clear)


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
	units = _delivered_units(doc)
	for unit in units:
		coverage.void_serial(unit[1], reason)
	_clear_dealer(doc, units)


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
			source_detail=row.get("sales_invoice_item"),
		)


def _plan_rows(doc) -> list:
	"""The lines of plan Items. A line with no Item (free text) is not one."""
	return [
		row
		for row in doc.get("items") or []
		if row.get("item_code") and coverage.item_values(row.item_code).is_warranty_plan
	]
