# License: MIT
"""The "Apply" button of a supplier's PI, which is a Supplier Quotation.

The PI check (a separate release) wrote, on each line, what it found (`result`, `po_qty`, `list_rate`) and
the person chose what to do about the lines that need it (`decision`). Apply then, for the Purchase Order
the PI is for (the Supplier Quotation's `purchase_order`, a draft):

- writes each accepted price as a new dated Item Price (pi_prices.py);
- sets the PO line's quantity and rate to the accepted ones, and adds or removes the lines the person said to;
- points each PO line to its PI line (`supplier_quotation` and `supplier_quotation_item`), and writes the PI's
  number and date in the PO's `order_confirmation_no` and `order_confirmation_date`;
- submits the PO (Confirmed) when every line is settled.

Apply refuses while any line says "Ask supplier". A line that needs a decision and has none is left as it
is, and the PO stays a draft: choose, and press Apply again. Pressing it again is safe: it writes nothing
twice. Everything runs in one request, so a refusal part-way leaves no change behind. The Supplier
Quotation itself is not changed, and may be a draft or submitted.

The PI check owns the Supplier Quotation's `purchase_order` and the line columns it reads here.
"""

import frappe
from frappe.utils import getdate

from hub_erp.purchasing.pi_decisions import Action, decide
from hub_erp.purchasing.pi_prices import check_price_list, price_list_for, record_price
from hub_erp.purchasing.types.pi_apply_error import PiApplyError
from hub_erp.purchasing.types.pi_line import PiLine

SUPPLIER_QUOTATION = "Supplier Quotation"
PURCHASE_ORDER = "Purchase Order"
PO_ITEMS = "items"


@frappe.whitelist(methods=["POST"])
def apply_pi(supplier_quotation: str) -> dict:
	"""Applies the PI to its draft PO. Returns what it did: `prices` written, `lines` of the PO changed,
	`open` item codes still waiting for a decision, and whether the PO is now `confirmed`."""
	sq = frappe.get_doc(SUPPLIER_QUOTATION, supplier_quotation)
	sq.check_permission("read")
	try:
		return _apply(sq)
	except PiApplyError as error:
		frappe.throw(str(error))


def _apply(sq) -> dict:
	po = _draft_po(sq)
	lines = [_pi_line(row) for row in sq.items]
	actions = {line.name: decide(line) for line in lines}
	asking = [line.item_code for line in lines if actions[line.name] is Action.ASK]
	if asking:
		raise PiApplyError(
			frappe._("Ask the supplier first. These lines say Ask supplier: {0}.").format(", ".join(asking))
		)

	pi_date = getdate(sq.transaction_date)
	price_list = price_list_for(sq.supplier)
	check_price_list(price_list, sq.currency)
	note = frappe._("PI {0} ({1})").format(sq.quotation_number, sq.name)
	pi_lines = set(actions)
	free_rows: dict[str, list] = {}
	for row in po.get(PO_ITEMS):
		free_rows.setdefault(row.item_code, []).append(row)

	prices = changed = 0
	open_items = []
	for line in lines:
		action = actions[line.name]
		if action is Action.OPEN:
			open_items.append(line.item_code)
			_take_row(free_rows, line, pi_lines)
			continue
		row = _po_row(po, free_rows, line, action, pi_lines)
		if action is Action.REMOVE:
			if row is not None:
				po.remove(row)
				changed += 1
			continue
		before = (row.qty, row.rate)
		if action in (Action.ACCEPT, Action.ADD):
			row.qty = line.qty
		if line.rate:
			prices += record_price(line, sq.supplier, price_list, pi_date, note)
			row.price_list_rate = row.rate = line.rate
		row.supplier_quotation = sq.name
		row.supplier_quotation_item = line.name
		changed += (row.qty, row.rate) != before

	# A PO line the PI has no line for is still waiting for one.
	open_items += [row.item_code for rows in free_rows.values() for row in rows]
	confirmed = not open_items
	if confirmed and not po.get(PO_ITEMS):
		raise PiApplyError(
			frappe._("Every line of Purchase Order {0} is removed. Cancel the order instead.").format(po.name)
		)
	po.order_confirmation_no = sq.quotation_number
	po.order_confirmation_date = pi_date
	po.submit() if confirmed else po.save()
	return {"prices": prices, "lines": changed, "open": open_items, "confirmed": confirmed}


def _draft_po(sq):
	"""The draft Purchase Order the PI is for. The user must be able to write it."""
	if sq.docstatus == 2:
		raise PiApplyError(frappe._("This PI is cancelled."))
	if not sq.get("purchase_order"):
		raise PiApplyError(frappe._("Choose the Purchase Order this PI is for, then apply."))
	if not sq.quotation_number:
		raise PiApplyError(frappe._("Enter the PI number (Quotation Number), then apply."))
	po = frappe.get_doc(PURCHASE_ORDER, sq.purchase_order)
	po.check_permission("write")
	if po.docstatus != 0:
		raise PiApplyError(
			frappe._("Purchase Order {0} is not a draft any more, so the PI cannot change it.").format(
				po.name
			)
		)
	if po.supplier != sq.supplier:
		raise PiApplyError(
			frappe._("Purchase Order {0} is for supplier {1}, not {2}.").format(
				po.name, po.supplier, sq.supplier
			)
		)
	return po


def _po_row(po, free_rows: dict[str, list], line: PiLine, action: Action, pi_lines: set[str]):
	"""The PO line a PI line is for: the one an earlier Apply linked to it, else for a line to add a new one,
	else the next one of the same item no PI line has. None: a line to remove that is gone already."""
	if action is Action.ADD:
		row = _linked_row(free_rows, line)
		if row is None:
			row = po.append(
				PO_ITEMS, {"item_code": line.item_code, "uom": line.uom, "schedule_date": po.schedule_date}
			)
		return row
	row = _take_row(free_rows, line, pi_lines)
	if row is None and action is not Action.REMOVE:
		raise PiApplyError(
			frappe._("{0} is not on Purchase Order {1} any more. Run the check again.").format(
				line.item_code, po.name
			)
		)
	return row


def _take_row(free_rows: dict[str, list], line: PiLine, pi_lines: set[str]):
	"""The PO line an earlier Apply linked to `line`, else the next one of the item that no line of this PI
	has, or None."""
	row = _linked_row(free_rows, line)
	if row is None:
		row = _pop_first(free_rows, line, lambda row: row.get("supplier_quotation_item") not in pi_lines)
	return row


def _linked_row(free_rows: dict[str, list], line: PiLine):
	"""The PO line an earlier Apply linked to `line`, or None."""
	return _pop_first(free_rows, line, lambda row: row.get("supplier_quotation_item") == line.name)


def _pop_first(free_rows: dict[str, list], line: PiLine, wanted):
	rows = free_rows.get(line.item_code) or []
	row = next((row for row in rows if wanted(row)), None)
	if row is not None:
		rows.remove(row)
	return row


def _pi_line(row) -> PiLine:
	return PiLine(
		name=row.name,
		item_code=row.item_code,
		uom=row.uom,
		qty=row.qty or 0,
		rate=row.rate or 0,
		po_qty=row.get("po_qty") or 0,
		list_rate=row.get("list_rate") or 0,
		result=row.get("result") or "",
		decision=row.get("decision") or "",
	)
