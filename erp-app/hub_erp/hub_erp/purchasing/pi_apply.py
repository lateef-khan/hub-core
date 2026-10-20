# License: MIT
"""The "Apply" button of a supplier's PI, which is a Supplier Quotation.

The PI check (a separate release) wrote, on each line, what it found (`result`, `po_qty`, `list_rate`) and
the person chose what to do about the lines that need it (`decision`). Apply then, for the Purchase Order
the PI is for (the Supplier Quotation's `purchase_order`, a draft):

- writes each accepted price as a new dated Item Price (pi_prices.py);
- sets the PO lines' rate, and quantity, to the accepted ones, and adds or removes the items the person said to.
  As in the check, all the lines of one item are one group: the item's total, accepted or kept, goes on one
  PO line;
- points each PO line to its PI line (`supplier_quotation` and `supplier_quotation_item`), and writes the PI's
  number and date in the PO's `order_confirmation_no` and `order_confirmation_date`;
- submits the PO (Confirmed) when every line is settled.

Apply refuses while any line says "Ask supplier". An item with a line that needs a decision and has none is
left as it is, and the PO stays a draft: choose, and press Apply again. Pressing it again is safe: it writes nothing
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
	# The check counts an item's PI lines, and its PO lines, as one: so does Apply.
	pi_groups: dict[str, list[PiLine]] = {}
	for line in lines:
		pi_groups.setdefault(line.item_code, []).append(line)
	po_groups: dict[str, list] = {}
	for row in po.get(PO_ITEMS):
		po_groups.setdefault(row.item_code, []).append(row)

	for item_code, group in pi_groups.items():
		if not {Action.OPEN, Action.REMOVE} & {actions[line.name] for line in group}:
			_check_one_rate(item_code, group)

	prices = changed = 0
	open_items = []
	for item_code, group in pi_groups.items():
		group_actions = {actions[line.name] for line in group}
		rows = po_groups.pop(item_code, [])
		if Action.OPEN in group_actions:
			# Its PO lines stay as they are, unlinked: ERPNext refuses a link to a PI line of another rate.
			open_items.append(item_code)
			continue
		if Action.REMOVE in group_actions:
			for row in rows:
				po.remove(row)
			changed += len(rows)
			continue
		before = {id(row): (row.qty, row.rate) for row in rows}
		if not rows and Action.ADD in group_actions:
			rows = [_add_row(po, group[0])]
		elif not rows:
			raise PiApplyError(
				frappe._("{0} is not on Purchase Order {1} any more. Run the check again.").format(
					item_code, po.name
				)
			)
		for line in group:
			for row in rows:
				_check_unit(row, line)
		# The item's total, the accepted one or the PO's, goes on one PO line, and its other PO lines go:
		# ERPNext links a PI line to one PO line only.
		if group_actions & {Action.ACCEPT, Action.ADD}:
			qty = sum(line.qty for line in group)
		else:
			qty = sum(row.qty for row in rows)
		row = rows[0]
		for extra in rows[1:]:
			po.remove(extra)
		changed += len(rows) - 1
		row.qty = qty
		line = group[0]
		if line.rate:
			prices += record_price(line, sq.supplier, price_list, pi_date, note)
			row.price_list_rate = row.rate = line.rate
		_link(row, sq, line)
		changed += (row.qty, row.rate) != before.get(id(row))

	# A PO line the PI has no line for is still waiting for one.
	open_items += [item_code for item_code in po_groups]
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


def _add_row(po, line: PiLine):
	# qty 0: Apply sets the item's accepted total on it next.
	return po.append(
		PO_ITEMS, {"item_code": line.item_code, "uom": line.uom, "qty": 0, "schedule_date": po.schedule_date}
	)


def _check_one_rate(item_code: str, group: list[PiLine]) -> None:
	"""The item's PO lines take one price, so its PI lines must all have the same one."""
	rates = sorted({line.rate for line in group})
	if len(rates) > 1:
		raise PiApplyError(
			frappe._(
				"The PI lines of {0} have different prices: {1}. Give them one price, then apply."
			).format(item_code, ", ".join(str(rate) for rate in rates))
		)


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
