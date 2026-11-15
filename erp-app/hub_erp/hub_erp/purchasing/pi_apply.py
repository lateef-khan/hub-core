# License: MIT
"""The "Apply" button of a supplier's PI, which is a Supplier Quotation.

The PI check (`supplier_pi/`) wrote, on each line, what it found (`result`, `po_qty`, `list_rate`) and
the person chose what to do about the lines that need it (`decision`). Apply then, for the Purchase Order
the PI is for (the Supplier Quotation's `purchase_order`, a draft):

- writes each accepted price as a new dated Item Price (pi_prices.py);
- sets the PO line's quantity and rate to the accepted ones, and adds or removes the lines the person said to.
  An item is on one line of the PO and one line of the PI, as ERPNext keeps it; Apply refuses an item on more
  lines;
- points each PO line to its PI line (`supplier_quotation` and `supplier_quotation_item`), and writes the PI's
  number and date in the PO's `order_confirmation_no` and `order_confirmation_date`;
- submits the PO (Confirmed) when every line is settled.

Apply refuses while any line says "Ask supplier". A line that needs a decision and has none is left as it
is, with its PO line, and the PO stays a draft: choose, and press Apply again. Pressing it again is safe: it writes nothing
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
	_check_one_line_per_item(lines, frappe._("the PI"))
	_check_one_line_per_item(po.get(PO_ITEMS), frappe._("Purchase Order {0}").format(po.name))
	free_rows = {row.item_code: row for row in po.get(PO_ITEMS)}

	prices = changed = 0
	open_items = []
	for line in lines:
		action = actions[line.name]
		row = free_rows.pop(line.item_code, None)
		if action is Action.OPEN:
			# Its PO line stays as it is, unlinked: ERPNext refuses a link to a PI line of another rate.
			open_items.append(line.item_code)
			continue
		if action is Action.REMOVE:
			if row is not None:
				po.remove(row)
				changed += 1
			continue

		written, row_changed = _settle_line(po, sq, line, action, row, price_list, pi_date, note)
		prices += written
		changed += row_changed

	# A PO line the PI has no line for is still waiting for one.
	open_items += list(free_rows)
	confirmed = not open_items
	if confirmed and not po.get(PO_ITEMS):
		raise PiApplyError(
			frappe._("Every line of Purchase Order {0} is removed. Cancel the order instead.").format(po.name)
		)
	po.order_confirmation_no = sq.quotation_number
	po.order_confirmation_date = pi_date
	po.submit() if confirmed else po.save()
	return {"prices": prices, "lines": changed, "open": open_items, "confirmed": confirmed}


def _settle_line(po, sq, line: PiLine, action, row, price_list, pi_date, note) -> tuple[int, bool]:
	"""Give the PO line (`row`, None when the PO has none) of a PI line the person accepted, added or kept the PI's
	quantity (when accepted or added) and rate, and link it to the PI line. Returns how many prices were written and
	whether the PO line changed."""
	before = None
	if row is not None:
		before = (row.qty, row.rate)
	elif action is Action.ADD:
		row = _add_row(po, line)
	else:
		raise PiApplyError(
			frappe._("{0} is not on Purchase Order {1} any more. Run the check again.").format(
				line.item_code, po.name
			)
		)

	_check_unit(row, line)
	if action in (Action.ACCEPT, Action.ADD):
		row.qty = line.qty

	prices = 0
	if line.rate:
		prices = record_price(line, sq.supplier, price_list, pi_date, note)
		row.price_list_rate = row.rate = line.rate
	_link(row, sq, line)
	return prices, (row.qty, row.rate) != before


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


def _add_row(po, line: PiLine):
	# qty 0: Apply sets the PI's quantity on it next.
	return po.append(
		PO_ITEMS, {"item_code": line.item_code, "uom": line.uom, "qty": 0, "schedule_date": po.schedule_date}
	)


def _check_one_line_per_item(rows, where: str) -> None:
	"""Apply pairs one PI line with one PO line. ERPNext's setup wizard turns Buying Settings'
	`allow_multiple_items` on, so a PO or a PI may hold an item on two lines; refuse those."""
	seen = set()
	for row in rows:
		if row.item_code in seen:
			raise PiApplyError(
				frappe._("{0} is on more than one line of {1}. Put it on one line, then apply.").format(
					row.item_code, where
				)
			)
		seen.add(row.item_code)


def _check_unit(row, line: PiLine) -> None:
	"""ERPNext links a PO line only to a PI line in the same unit, and Apply converts no quantity or price."""
	if row.uom != line.uom:
		raise PiApplyError(
			frappe._(
				"{0} is in {1} on the PI and in {2} on the Purchase Order. Put the PI line in {2}, then apply."
			).format(line.item_code, line.uom, row.uom)
		)


def _link(row, sq, line: PiLine) -> None:
	row.supplier_quotation = sq.name
	row.supplier_quotation_item = line.name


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
