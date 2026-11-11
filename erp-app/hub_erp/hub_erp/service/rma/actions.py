# License: MIT
"""The buttons of an RMA, and "Make RMA" on the documents it starts from.

Every button works on the authorized (submitted) RMA's lines: those picked in the grid, or, with none picked, all the
lines it fits. Each makes a **draft** of the ERPNext document of the line's outcome and writes its name on the line,
so a person has the final say by submitting it. Nothing here submits (an AI agent may press these too). The
documents tell the line when they are submitted or cancelled (`events.py`).

| Outcome | Button | Makes |
| --- | --- | --- |
| Refund, unit comes in | Receive | a sales return of the sale (a Delivery Note return that issues the credit note, or a Sales Invoice return that updates stock) |
| Refund, unit stays | Make Credit Note | a Sales Invoice return that does not update stock |
| Replace, unit comes in | Receive | a Stock Entry of the unit at zero value |
| Replace | Make Replacement Order | a Sales Order for the new unit, at rate 0 when the old unit's parts are covered |
| Repair, Return | Mark Received, Mark Returned | nothing: the unit stays the customer's and is never put into stock |
| Repair | Make Warranty Claim | a Warranty Claim for the unit |
| Refund, Replace | Return to Supplier | a Purchase Receipt return of the unit, against the receipt that brought it in |
"""

import json

import frappe
from erpnext.controllers.sales_and_purchase_return import make_return_doc
from erpnext.stock.serial_batch_bundle import get_serial_nos
from frappe import _
from frappe.utils import flt, getdate, nowdate

from hub_erp.service import sales, warranty_gate
from hub_erp.service.agent_access.rights import ROLE as AGENT_ROLE
from hub_erp.service.rma import lines, rule
from hub_erp.service.settings import SUPPORT_SETTINGS

RMA = "RMA"
DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"
STOCK_ENTRY = "Stock Entry"
PURCHASE_RECEIPT = "Purchase Receipt"
SALES_ORDER = "Sales Order"
MATERIAL_RECEIPT = "Material Receipt"
SOURCES = (DELIVERY_NOTE, SALES_INVOICE)
SOURCE_ROW_FIELD = {
	DELIVERY_NOTE: "dn_detail",
	SALES_INVOICE: "sales_invoice_item",
	PURCHASE_RECEIPT: "purchase_receipt_item",
}


@frappe.whitelist()
def make_rma(source_doctype: str, source_name: str):
	"""Opens an RMA for a Delivery Note, a Sales Invoice, a Serial No or an Issue, with a line for each unit
	(Delivery Note, Sales Invoice) or the one unit (Serial No, Issue). Like ERPNext's own "Make" buttons, it
	is not saved until the person saves it."""
	if source_doctype not in (DELIVERY_NOTE, SALES_INVOICE, "Serial No", "Issue"):
		frappe.throw(_("An RMA cannot start from a {0}.").format(_(source_doctype)))
	source = frappe.get_doc(source_doctype, source_name)
	source.check_permission("read")
	frappe.has_permission(RMA, "create", throw=True)
	rma = frappe.new_doc(RMA)
	rma.company = source.get("company") or frappe.defaults.get_user_default("Company")  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start
	rma.customer = source.get("customer")
	if source_doctype == "Issue":
		rma.issue = source.name
	if source_doctype == "Serial No":
		units = [(source.item_code, source.name)]
		rma.company = source.company
	elif source_doctype == "Issue":
		units = [(source.item_code, source.serial_no)] if source.serial_no else []
	else:
		units = _sold_units(source)
	here = (source_doctype, source_name) if source_doctype in SOURCES else (None, None)
	for item_code, serial_no in units:
		against_doctype, against_name = (lines.sale_of(serial_no) if serial_no else None) or here
		rma.append(
			"items",
			{
				"item_code": item_code,
				"serial_no": serial_no,
				"qty": 1,
				"against_doctype": against_doctype,
				"against_name": against_name,
			},
		)
	return rma


def _sold_units(source) -> list[tuple[str, str | None]]:
	"""The (item code, serial no) of every unit a Delivery Note or Sales Invoice sold, and one with no serial for
	each line of an item that has none."""
	updates_stock = source.doctype == DELIVERY_NOTE or source.update_stock
	units = sales._delivered_units(source) if updates_stock else sales._billed_units(source, limited=False)
	sold = [(item_code, serial_no) for item_code, serial_no, _line in units]
	with_serials = {item_code for item_code, _serial_no in sold}
	return sold + [
		(row.item_code, None) for row in source.get("items") or [] if row.item_code not in with_serials
	]


@frappe.whitelist()
def receive(name: str, rows=None) -> list[dict]:
	"""A Refund or Replace line whose type receives the unit: a draft sales return for a Refund (one for each
	Delivery Note or Sales Invoice that sold it), and one draft Stock Entry for the Replace lines."""
	rma = _authorized(name)
	picked = _pick(rma, rows, _can_receive, _("be received"))
	made = []
	sources = {}
	for line in picked:
		if _outcome(line) == rule.REFUND:
			sources.setdefault(_sold_on(line), []).append(line)
	for (doctype, source_name), group in sources.items():
		extra = {"issue_credit_note": 1} if doctype == DELIVERY_NOTE else {"update_stock": 1}
		made.append(_sales_return(rma, doctype, source_name, group, extra, received=True))
	replaced = [line for line in picked if _outcome(line) == rule.REPLACE]
	if replaced:
		made.append(_receipt_entry(rma, replaced))
	return made


@frappe.whitelist()
def make_credit_note(name: str, rows=None) -> list[dict]:
	"""A Refund line whose type does not receive the unit: a draft Sales Invoice return that does not update
	stock, against the invoice that billed the sale."""
	rma = _authorized(name)
	by_invoice = {}
	for line in _pick(rma, rows, _can_credit, _("be credited")):
		by_invoice.setdefault(_invoice_of(line), []).append(line)
	return [
		_sales_return(rma, SALES_INVOICE, invoice, group, {"update_stock": 0}, received=False)
		for invoice, group in by_invoice.items()
	]


@frappe.whitelist()
def make_replacement_order(name: str, rows=None) -> list[dict]:
	"""A Replace line: one draft Sales Order for the new units. A unit whose parts are covered is sold at rate 0;
	the others at the price list's rate. The person can change the Item first: a replacement need not be the same
	product. A free line is marked `given_under_warranty`: the Delivery Note and the Sales Invoice post its cost
	to the Company's Warranty Expense Account (`billing.set_warranty_expense_account`). Each line keeps its RMA line
	(`rma_item`), so the order's own check (`warranty_gate.check_order`) finds the old unit on every save."""
	rma = _authorized(name)
	picked = _pick(rma, rows, _can_replace, _("get a replacement order"))
	frappe.has_permission(SALES_ORDER, "create", throw=True)
	order = frappe.new_doc(SALES_ORDER)
	order.update(
		{
			"customer": rma.customer,
			"company": rma.company,
			"transaction_date": nowdate(),
			"delivery_date": nowdate(),
			"po_no": rma.name,
		}
	)
	for line in picked:
		order.append("items", {"item_code": line.item_code, "qty": line.qty, "delivery_date": nowdate()})
	order.run_method("set_missing_values")
	for line, row in zip(picked, order.items, strict=True):
		row.rma_item = line.name
		if warranty_gate.replacement_covered(line.serial_no, order.transaction_date):
			row.rate = 0
			row.price_list_rate = 0
			row.discount_percentage = 0
			row.given_under_warranty = 1
	order.run_method("calculate_taxes_and_totals")
	order.insert()
	for line, row in zip(picked, order.items, strict=True):
		_record(
			rma,
			line,
			{"sales_order": order.name, "sales_order_item": row.name},
			_("Sales Order {0} is the replacement.").format(order.name),
		)
	return [_made(order)]


@frappe.whitelist()
def make_warranty_claim(name: str, row: str) -> list[dict]:
	"""A Repair line: a Warranty Claim for the unit, with the RMA and the Issue linked."""
	rma = _authorized(name)
	line = _pick(rma, [row], _can_claim, _("get a Warranty Claim"))[0]
	frappe.has_permission("Warranty Claim", "create", throw=True)
	claim = frappe.new_doc("Warranty Claim")
	claim.update(
		{
			"rma": rma.name,
			"issue": rma.issue,
			"serial_no": line.serial_no,
			"item_code": line.item_code,
			"customer": rma.customer,
			"company": rma.company,
			"complaint": (frappe.db.get_value("Issue", rma.issue, "description") if rma.issue else None)
			or _("Sent in under {0}.").format(rma.name),
		}
	)
	claim.insert()
	_record(
		rma, line, {"warranty_claim": claim.name}, _("Warranty Claim {0} mends the unit.").format(claim.name)
	)
	return [_made(claim)]


@frappe.whitelist()
def mark_received(name: str, rows=None, received_on: str | None = None) -> list[dict]:
	"""A Repair or Return line: the unit arrived. Nothing is made and nothing goes into stock."""
	_check_not_agent()
	rma = _authorized(name)
	day = _day(received_on)
	for line in _pick(rma, rows, _can_mark_received, _("be marked received")):
		_record(
			rma,
			line,
			{"received_qty": line.qty, "received_on": day},
			_("The unit arrived on {0}.").format(day),
		)
	return []


@frappe.whitelist()
def mark_returned(name: str, rows=None, returned_on: str | None = None) -> list[dict]:
	"""A Repair or Return line: the unit went back to the customer. A Repair line waits for its claim to be
	Closed."""
	_check_not_agent()
	rma = _authorized(name)
	day = _day(returned_on)
	for line in _pick(rma, rows, _can_mark_returned, _("be marked returned")):
		_record(rma, line, {"returned_on": day}, _("The unit went back on {0}.").format(day))
	return []


@frappe.whitelist()
def return_to_supplier(
	name: str, rows=None, supplier_rma_no: str | None = None, purchase_receipt: str | None = None
) -> list[dict]:
	"""A Refund or Replace line whose unit is in stock: a draft Purchase Receipt return against the receipt that
	brought the unit in (the one on the Serial No, or `purchase_receipt`). `supplier_rma_no` is the supplier's own
	number for the return."""
	rma = _authorized(name)
	frappe.has_permission(PURCHASE_RECEIPT, "create", throw=True)
	by_receipt = {}
	for line in _pick(rma, rows, _can_return_to_supplier, _("be returned to the supplier")):
		by_receipt.setdefault(purchase_receipt or _bought_on(line), []).append(line)
	made = []
	for receipt, group in by_receipt.items():
		source = frappe.get_doc(PURCHASE_RECEIPT, receipt)
		doc = make_return_doc(PURCHASE_RECEIPT, receipt)
		_keep_units(doc, source, group)
		doc.supplier_rma_no = supplier_rma_no
		doc.insert()
		for line in group:
			_record(
				rma,
				line,
				{"supplier_return": doc.name},
				_("{0} {1} sends it on to the supplier.").format(_(PURCHASE_RECEIPT), doc.name),
			)
		made.append(_made(doc))
	return made


def _authorized(name: str):
	rma = frappe.get_doc(RMA, name)
	rma.check_permission("write")
	if rma.docstatus != 1:
		frappe.throw(_("Submit the RMA first: an RMA is authorized when it is submitted."))
	return rma


def _check_not_agent() -> None:
	"""The AI agent opens drafts; a person says a unit arrived or left."""
	if frappe.session.user != "Administrator" and AGENT_ROLE in frappe.get_roles():
		frappe.throw(
			_("A person records that a unit arrived or went back. Add a comment instead."),
			frappe.PermissionError,
		)


def _day(value: str | None):
	day = getdate(value or nowdate())
	if day > getdate(nowdate()):
		frappe.throw(_("{0} is in the future.").format(day))
	return day


def _pick(rma, rows, fits, what: str) -> list:
	"""The lines asked for (all, when none are named) that `fits`. A line that was named and does not fit is an
	error: a person who picked it should hear why nothing happened to it."""
	wanted = set(json.loads(rows) if isinstance(rows, str) else rows or [])
	chosen = [row for row in rma.items if not wanted or row.name in wanted]
	if wanted:
		for row in chosen:
			if not fits(row):
				frappe.throw(_("Row {0} of {1} cannot {2}.").format(row.idx, rma.name, what))
	chosen = [row for row in chosen if fits(row)]
	if not chosen:
		frappe.throw(_("No line of {0} can {1}.").format(rma.name, what))
	return chosen


def _outcome(line) -> str:
	return lines.type_values(line.rma_type).outcome


def _kind(line):
	return lines.type_values(line.rma_type)


def _can_receive(line) -> bool:
	kind = _kind(line)
	return (
		kind.outcome in (rule.REFUND, rule.REPLACE)
		and bool(kind.receive_unit)
		and not line.received_on
		and not lines.is_live(line.receipt_doctype, line.receipt_name)
	)


def _can_credit(line) -> bool:
	kind = _kind(line)
	return (
		kind.outcome == rule.REFUND
		and not kind.receive_unit
		and not line.credit_note
		and not lines.is_live(line.receipt_doctype, line.receipt_name)
	)


def _can_replace(line) -> bool:
	return _outcome(line) == rule.REPLACE and not lines.is_live("Sales Order", line.sales_order)


def _can_claim(line) -> bool:
	return _outcome(line) == rule.REPAIR and not lines.is_live("Warranty Claim", line.warranty_claim)


def _can_mark_received(line) -> bool:
	return _outcome(line) in rule.CUSTOMER_KEPT and not line.received_on


def _can_mark_returned(line) -> bool:
	claim_open = line.warranty_claim and not lines.view(line).warranty_claim_closed
	return (
		_outcome(line) in rule.CUSTOMER_KEPT
		and bool(line.received_on)
		and not line.returned_on
		and not claim_open
	)


def _can_return_to_supplier(line) -> bool:
	return (
		_outcome(line) in (rule.REFUND, rule.REPLACE)
		and bool(line.received_on)
		and bool(line.serial_no)
		and not lines.is_live(PURCHASE_RECEIPT, line.supplier_return)
	)


def _record(rma, line, values: dict, note: str) -> None:
	lines.record(frappe._dict(name=line.name, parent=rma.name), values, note)


def _made(doc) -> dict:
	return {"doctype": doc.doctype, "name": doc.name}


def _sold_on(line) -> tuple[str, str]:
	if not (line.against_doctype and line.against_name):
		frappe.throw(
			_("Row {0}: enter the Delivery Note or Sales Invoice that sold the unit.").format(line.idx)
		)
	return line.against_doctype, line.against_name


def _invoice_of(line) -> str:
	"""The submitted Sales Invoice that billed the line's sale: the sale itself, or the invoice of its Delivery Note."""
	doctype, name = _sold_on(line)
	if doctype == SALES_INVOICE:
		return name
	for parent in frappe.get_all(
		"Sales Invoice Item",
		filters={"delivery_note": name, "item_code": line.item_code, "docstatus": 1},
		pluck="parent",
		parent_doctype=SALES_INVOICE,
	):
		if not frappe.db.get_value(SALES_INVOICE, parent, "is_return"):
			return parent
	frappe.throw(_("Row {0}: no submitted Sales Invoice bills {1}. Bill it first.").format(line.idx, name))


def _bought_on(line) -> str:
	doctype, name = frappe.db.get_value("Serial No", line.serial_no, ["reference_doctype", "reference_name"])
	if doctype != PURCHASE_RECEIPT:
		frappe.throw(
			_("Row {0}: {1} did not come in on a Purchase Receipt. Pick the receipt.").format(
				line.idx, line.serial_no
			)
		)
	return name


def _source_row(source, line, by_item: bool = False):
	"""The line of the sale (or the purchase) that holds the unit, or, for an item with no serial (or `by_item`: an
	invoice that did not move the stock holds no serials), the line of that item."""
	for row in source.get("items") or []:
		serials = (
			get_serial_nos(row.get("serial_and_batch_bundle")) if row.get("serial_and_batch_bundle") else []
		)
		serials += [serial for serial in (row.get("serial_no") or "").split("\n") if serial.strip()]
		if (line.serial_no and line.serial_no in serials) or (
			not line.serial_no and row.item_code == line.item_code
		):
			return row
	frappe.throw(
		_(
			"Row {0}: {1} {2} does not hold {3}. If the goods went out on a Delivery Note, pick that one."
		).format(line.idx, _(source.doctype), source.name, line.serial_no or line.item_code)
	)


def _keep_units(doc, source, picked, by_item: bool = False) -> None:
	"""Cuts a return ERPNext mapped from a whole document down to the picked units: each kept row returns those
	serials, or that quantity."""
	link = SOURCE_ROW_FIELD[source.doctype]
	wanted: dict[str, dict] = {}
	for line in picked:
		entry = wanted.setdefault(_source_row(source, line, by_item).name, {"serials": [], "qty": 0})
		if line.serial_no and not by_item:
			entry["serials"].append(line.serial_no)
		entry["qty"] += 1 if line.serial_no else flt(line.qty)
	kept = []
	for row in doc.get("items"):
		entry = wanted.get(row.get(link))
		if entry is None:
			continue
		row.qty = -min(entry["qty"], abs(row.qty))
		row.stock_qty = row.qty * flt(row.conversion_factor or 1)
		if source.doctype == PURCHASE_RECEIPT:
			row.received_qty = row.qty
		if entry["serials"]:
			row.use_serial_batch_fields = 1
			row.serial_no = "\n".join(entry["serials"])
			row.serial_and_batch_bundle = None
		kept.append(row)
	if len(kept) != len(wanted):
		frappe.throw(
			_("{0} {1} has nothing left to return for these units.").format(_(source.doctype), source.name)
		)
	doc.set("items", kept)
	doc.run_method("calculate_taxes_and_totals")


def _sales_return(rma, doctype: str, source_name: str, picked: list, extra: dict, received: bool) -> dict:
	frappe.has_permission(doctype, "create", throw=True)
	source = frappe.get_doc(doctype, source_name)
	doc = make_return_doc(doctype, source_name)
	_keep_units(doc, source, picked, by_item=not received)
	doc.update(extra)
	doc.insert()
	for line in picked:
		values = {"receipt_doctype": doctype, "receipt_name": doc.name}
		_record(
			rma,
			line,
			values,
			_("{0} {1} takes the unit back.").format(_(doctype), doc.name)
			if received
			else _("Credit note {0} refunds the sale.").format(doc.name),
		)
	return _made(doc)


def _receipt_entry(rma, picked: list) -> dict:
	"""One draft Stock Entry that takes the replaced units into stock at zero value."""
	frappe.has_permission(STOCK_ENTRY, "create", throw=True)
	entry_type = (
		frappe.db.get_single_value(SUPPORT_SETTINGS, "rma_receipt_stock_entry_type") or MATERIAL_RECEIPT
	)
	entry = frappe.new_doc(STOCK_ENTRY)
	entry.update(
		{
			"stock_entry_type": entry_type,
			"purpose": frappe.db.get_value("Stock Entry Type", entry_type, "purpose"),
			"company": rma.company,
			"remarks": _("Received under {0}.").format(rma.name),
		}
	)
	default_warehouse = frappe.get_cached_value("Company", rma.company, "default_warehouse_for_sales_return")
	for line in picked:
		warehouse = _kind(line).receipt_warehouse or default_warehouse
		if not warehouse:
			frappe.throw(
				_("Row {0}: set a Receipt Warehouse on the RMA Type {1}.").format(line.idx, line.rma_type)
			)
		row = {
			"item_code": line.item_code,
			"qty": line.qty,
			"t_warehouse": warehouse,
			"allow_zero_valuation_rate": 1,
			"basic_rate": 0,
		}
		if line.serial_no:
			row.update({"use_serial_batch_fields": 1, "serial_no": line.serial_no})
		entry.append("items", row)
	entry.insert()
	for line in picked:
		_record(
			rma,
			line,
			{"receipt_doctype": STOCK_ENTRY, "receipt_name": entry.name},
			_("Stock Entry {0} takes the unit in.").format(entry.name),
		)
	return _made(entry)
