# License: MIT
"""Parts and billing from the Warranty Claim: the ERP's own Quotation, Sales Order, Sales Invoice and Stock Entry,
made from the claim's part rows and its visits' time.

- "Make Quotation" and "Make Sales Order" (`make_quotation`, `make_sales_order`) open a document with one line per
  Add part that is not yet on a live Quotation or Sales Order. A covered part is a free line (rate 0, 100% discount,
  `given_under_warranty`), so the quotation shows what the warranty gives. Neither is saved until a person saves it.
  Each line keeps the part row it came from (`warranty_claim_part`); the ERP's mapper carries that, and the claim,
  down Quotation, Sales Order, Delivery Note and Sales Invoice.
- A saved Sales Order tells the claim (`on_order_update`): its `sales_order`, and each part row's `sales_order_item`.
  Cancelling or deleting it puts them back (`on_order_gone`); a Stock Entry that is cancelled or deleted does the same for
  the part rows it took in (`on_entry_gone`).
- A free line's cost goes to the Company's Warranty Expense Account on the Delivery Note and the Sales Invoice
  (`set_warranty_expense_account`), so the cost of covered parts is on its own account.
- A submitted Delivery Note, or Sales Invoice that updates stock, that ships the last of a part row's order line
  writes itself on the row (`on_shipment_submit`); cancelling a shipment of the line takes it off again when the line
  is no longer all shipped (`on_shipment_gone`).
- A claim whose work is only parts closes itself when the last of them has gone out and no visit of it is open
  (`close_when_parts_done`), so its Issue resolves as it does when a visit closes the claim. A cancelled shipment
  that leaves a part of such a claim unshipped opens it again, and its Resolved Issue too (`reopen_when_parts_undone`).
- "Make Sales Invoice" (`make_sales_invoice`) bills what the Sales Orders of the claim still have unbilled, and
  adds the billable, unbilled time of its visits' submitted Timesheets: the Sales Invoice's own `timesheets` table
  and one labor line of the Labor Item in Support Settings. The ERP marks the Timesheets Billed when it is submitted.
- "Receive removed parts" (`receive_removed_parts`) makes one draft Stock Entry that takes each Remove part into the
  row's warehouse, else the Defective Parts Warehouse, at zero value.
- A removed part in stock then has a next step: "Scrap removed parts" (`scrap_removed_parts`), one draft Stock Entry
  that takes it out of that warehouse, or "Return removed parts to supplier" (`return_removed_parts`), one draft
  Purchase Receipt return to the supplier a person names. The draft's name is written on each row (`sent_out_name`),
  and cancelling or deleting it takes the name off again (`on_sent_out_gone`).
- `billing_summary` is what the form shows under the parts: what the claim costs the warranty and what the customer
  pays, and which buttons have work to do.

Nothing here submits: a person has the final say (an AI agent may press these buttons too).
"""

import frappe
from frappe import _
from frappe.utils import flt, now_datetime, nowdate

from hub_erp.service import billing_rule as rule
from hub_erp.service import claims
from hub_erp.service.billing_rule import PricedPart
from hub_erp.service.rma.lines import is_live
from hub_erp.service.settings import SUPPORT_SETTINGS

WARRANTY_CLAIM = "Warranty Claim"
PART = "Warranty Claim Part"
QUOTATION = "Quotation"
SALES_ORDER = "Sales Order"
SALES_INVOICE = "Sales Invoice"
DELIVERY_NOTE = "Delivery Note"
STOCK_ENTRY = "Stock Entry"
TASK = "Task"
TIME_ROW = "Timesheet Detail"
MATERIAL_RECEIPT = "Material Receipt"
MATERIAL_ISSUE = "Material Issue"
PURCHASE_RECEIPT = "Purchase Receipt"
CANCELLED = "Cancelled"
CLOSED = "Closed"
COMPLETED = "Completed"
FULLY_COMPLETED = "Fully Completed"
OPEN_CLAIM = ("Open", "Work In Progress")
# A Quotation in one of these states no longer holds its parts.
LOST_QUOTATION = ("Lost", "Expired")


@frappe.whitelist()
def make_quotation(source_name: str):
	"""Opens a Quotation for the parts of a Warranty Claim that are on no live Quotation or Sales Order."""
	claim = _claim(source_name, QUOTATION)
	return _selling_document(QUOTATION, claim, _parts_to_order(claim))


@frappe.whitelist()
def make_sales_order(source_name: str):
	"""Opens a Sales Order for the parts of a Warranty Claim that are on no live Quotation or Sales Order. A part that
	is on a Quotation is ordered from the Quotation (Create > Sales Order), which carries its lines."""
	claim = _claim(source_name, SALES_ORDER)
	return _selling_document(SALES_ORDER, claim, _parts_to_order(claim))


@frappe.whitelist()
def make_sales_invoice(source_name: str):
	"""Opens a Sales Invoice for what the claim's Sales Orders have unbilled, with the billable time of its visits
	that no invoice has billed."""
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice as invoice_from_order

	claim = _claim(source_name, SALES_INVOICE)
	invoice = None
	for order in _orders_to_bill(claim.name):
		invoice = invoice_from_order(order, invoice)
	time_rows = _time_rows(claim.name, unbilled_only=True)
	if invoice is None and not time_rows:
		frappe.throw(
			_(
				"{0} has nothing to bill: no submitted Sales Order with parts left to bill, and no billable time."
			).format(claim.name)
		)
	if invoice is None:
		invoice = frappe.new_doc(SALES_INVOICE)
		invoice.update({"company": claim.company, "customer": claim.customer})
	invoice.warranty_claim = claim.name
	if time_rows:
		_add_time(invoice, time_rows)
	invoice.run_method("set_missing_values")
	invoice.run_method("calculate_taxes_and_totals")
	return invoice


@frappe.whitelist()
def receive_removed_parts(source_name: str) -> list[dict]:
	"""One draft Stock Entry that takes the Remove parts of the claim that are not in stock yet into stock at zero
	value, and writes its name on each row."""
	claim = _claim(source_name, STOCK_ENTRY)
	picked = rule.to_receive(claim.parts, _received(claim))
	if not picked:
		frappe.throw(_("{0} has no removed part left to receive.").format(claim.name))
	entry_type = _setting("removed_parts_stock_entry_type") or MATERIAL_RECEIPT
	entry = frappe.new_doc(STOCK_ENTRY)
	entry.update(
		{
			"stock_entry_type": entry_type,
			"purpose": frappe.db.get_value("Stock Entry Type", entry_type, "purpose"),
			"company": claim.company,
			"remarks": _("Removed parts of {0}.").format(claim.name),
		}
	)
	for row in picked:
		warehouse = _removed_part_warehouse(row)
		if not frappe.db.get_value("Item", row.item_code, "is_stock_item"):
			frappe.throw(
				_("Row {0}: {1} is not a stock Item, so it cannot be put into stock.").format(
					row.idx, row.item_code
				)
			)
		line = {
			"item_code": row.item_code,
			"qty": row.qty,
			"t_warehouse": warehouse,
			"allow_zero_valuation_rate": 1,
			"basic_rate": 0,
		}
		if row.serial_no:
			line.update({"use_serial_batch_fields": 1, "serial_no": row.serial_no})
		entry.append("items", line)
	entry.insert()
	for row in picked:
		frappe.db.set_value(PART, row.name, "stock_entry", entry.name)
	_touch(claim.name)
	claim.add_comment("Info", _("Stock Entry {0} takes the removed parts in.").format(entry.name))
	return [{"doctype": STOCK_ENTRY, "name": entry.name}]


@frappe.whitelist()
def scrap_removed_parts(source_name: str) -> list[dict]:
	"""One draft Stock Entry that takes the removed parts of the claim that are in stock out of it, as scrap, and writes
	its name on each row."""
	claim = _claim(source_name, STOCK_ENTRY)
	picked = _parts_to_send_out(claim)
	entry = frappe.new_doc(STOCK_ENTRY)
	entry.update(
		{
			"stock_entry_type": MATERIAL_ISSUE,
			"purpose": MATERIAL_ISSUE,
			"company": claim.company,
			"remarks": _("Faulty parts of {0}, scrapped.").format(claim.name),
		}
	)
	for row in picked:
		line = {
			"item_code": row.item_code,
			"qty": row.qty,
			"s_warehouse": _removed_part_warehouse(row),
			"allow_zero_valuation_rate": 1,
		}
		if row.serial_no:
			line.update({"use_serial_batch_fields": 1, "serial_no": row.serial_no})
		entry.append("items", line)
	entry.insert()
	return _sent_out(claim, picked, entry, _("Stock Entry {0} scraps the removed parts."))


@frappe.whitelist()
def return_removed_parts(source_name: str, supplier: str, supplier_rma_no: str | None = None) -> list[dict]:
	"""One draft Purchase Receipt return that sends the removed parts of the claim that are in stock back to `supplier`,
	at zero value, and writes its name on each row. It is against no receipt: the faulty part came out of a customer's
	unit, not off a purchase. `supplier_rma_no` is the supplier's own number for the return."""
	claim = _claim(source_name, PURCHASE_RECEIPT)
	picked = _parts_to_send_out(claim)
	receipt = frappe.new_doc(PURCHASE_RECEIPT)
	receipt.update(
		{
			"is_return": 1,
			"supplier": supplier,
			"company": claim.company,
			"supplier_rma_no": supplier_rma_no,
			# The part is in stock at zero value: no price list or pricing rule gives it a price.
			"ignore_pricing_rule": 1,
			"remarks": _("Faulty parts of {0}, back to the supplier.").format(claim.name),
		}
	)
	for row in picked:
		line = {
			"item_code": row.item_code,
			"qty": -flt(row.qty),
			"received_qty": -flt(row.qty),
			"warehouse": _removed_part_warehouse(row),
			"price_list_rate": 0,
			"rate": 0,
			"allow_zero_valuation_rate": 1,
		}
		if row.serial_no:
			line.update({"use_serial_batch_fields": 1, "serial_no": row.serial_no})
		receipt.append("items", line)
	receipt.run_method("set_missing_values")
	receipt.insert()
	return _sent_out(
		claim, picked, receipt, _("Purchase Receipt {0} sends the removed parts back to the supplier.")
	)


def _parts_to_send_out(claim) -> list:
	picked = rule.to_send_out(claim.parts, _in_stock(claim), _gone_out(claim))
	if not picked:
		frappe.throw(_("{0} has no removed part in stock to scrap or send back.").format(claim.name))
	return picked


def _removed_part_warehouse(row) -> str:
	"""Where "Receive removed parts" put the part: the row's warehouse, else the Defective Parts Warehouse."""
	warehouse = row.warehouse or _setting("defective_parts_warehouse")
	if not warehouse:
		frappe.throw(
			_("Row {0}: name a Warehouse, or set the Defective Parts Warehouse in Support Settings.").format(
				row.idx
			)
		)
	return warehouse


def _sent_out(claim, picked: list, doc, note: str) -> list[dict]:
	for row in picked:
		frappe.db.set_value(PART, row.name, {"sent_out_doctype": doc.doctype, "sent_out_name": doc.name})
	_touch(claim.name)
	claim.add_comment("Info", note.format(doc.name))
	return [{"doctype": doc.doctype, "name": doc.name}]


@frappe.whitelist()
def billing_summary(source_name: str) -> dict:
	"""What the claim costs the warranty and what the customer pays, in the company's currency, and which buttons
	have work to do. The parts are priced the way the Sales Order will price them."""
	claim = _claim(source_name)
	priced = priced_parts(claim)
	labor = rule.labor_of(_time_rows(claim.name))
	totals = rule.totals(priced, labor)
	return {
		"parts_amount": totals.parts_amount,
		"labor_hours": labor.hours,
		"labor_amount": totals.labor_amount,
		"warranty_cost": totals.warranty_cost,
		"customer_pays": totals.customer_pays,
		"currency": frappe.get_cached_value("Company", claim.company, "default_currency"),
		"to_order": to_order_count(claim),
		"to_receive": len(rule.to_receive(claim.parts, _received(claim))),
		"to_send_out": len(rule.to_send_out(claim.parts, _in_stock(claim), _gone_out(claim))),
		"can_invoice": bool(_orders_to_bill(claim.name) or _time_rows(claim.name, unbilled_only=True)),
	}


def to_order_count(claim) -> int:
	"""How many `Add` part rows of the claim are on no live Quotation or Sales Order."""
	return len(rule.to_order(claim.get("parts"), _held(claim)))


def quotation_to_order(claim) -> str | None:
	"""A live Quotation that holds an `Add` part row no Sales Order holds yet, if any. Its Sales Order is made from it."""
	held = _held(claim)
	quoted = {
		held[row.name][1]
		for row in claim.get("parts")
		if row.action == rule.ADD and held.get(row.name, (None, None))[0] == QUOTATION
	}
	return max(quoted) if quoted else None


def on_order_update(doc, method=None) -> None:
	"""The `on_update` hook of Sales Order: a saved order of a claim tells the claim and its part rows."""
	if doc.get("warranty_claim"):
		refresh_claim_links(doc.warranty_claim)


def on_order_gone(doc, method=None) -> None:
	"""The `on_cancel` and `on_trash` hook of Sales Order: the claim and its part rows forget the order."""
	if doc.get("warranty_claim"):
		refresh_claim_links(doc.warranty_claim, gone=doc.name)


def on_entry_gone(doc, method=None) -> None:
	"""The `on_cancel` and `on_trash` hook of Stock Entry: a claim's part rows forget the entry that took them in, or
	that scraps them. (On delete this runs before the framework looks for what still links to the entry.)"""
	frappe.db.set_value(PART, {"stock_entry": doc.name}, "stock_entry", None, update_modified=False)
	on_sent_out_gone(doc)


def on_sent_out_gone(doc, method=None) -> None:
	"""The `on_cancel` and `on_trash` hook of Purchase Receipt (and part of Stock Entry's): a claim's part rows forget the
	scrap or the supplier return that took them out, so the buttons offer them again."""
	frappe.db.set_value(
		PART,
		{"sent_out_doctype": doc.doctype, "sent_out_name": doc.name},
		{"sent_out_doctype": None, "sent_out_name": None},
		update_modified=False,
	)


def on_shipment_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Delivery Note and Sales Invoice: each part row whose order line is now all delivered
	names this document as the one that shipped it. The ERP has counted the delivery on the Sales Order line by now
	(the document's own `on_submit` runs before its hooks). A return, and an invoice that moves no stock, ship nothing.
	Then each claim of those rows may close (`close_when_parts_done`): an invoice that moves no stock can finish a claim
	whose parts are not stock Items."""
	if doc.get("is_return"):
		return
	parts = parts_of(doc)
	if ships(doc):
		for part in parts:
			if rule.is_shipped(*ordered_and_delivered(part)):
				frappe.db.set_value(
					PART,
					part,
					{"delivery_doctype": doc.doctype, "delivery_name": doc.name},
					update_modified=False,
				)
	for claim in dict.fromkeys(frappe.db.get_value(PART, part, "parent") for part in parts):
		if claim:
			close_when_parts_done(claim, doc)


def close_when_parts_done(claim_name: str, doc) -> None:
	"""Closes a claim that is Open or Work In Progress, has no open visit, and whose `Add` parts are all done
	(`rule.parts_done`): shipped, or, for an Item that is not kept in stock, on a submitted Sales Invoice. The claim is
	saved as a person would close it in its form, with the system's rights, so its hooks resolve its Issue and finish an
	RMA's repair line. A claim with an open visit waits for the visit, which closes it."""
	claim = frappe.get_doc(WARRANTY_CLAIM, claim_name)
	if claim.status not in OPEN_CLAIM or frappe.db.exists(
		TASK, {"warranty_claim": claim_name, "status": ("not in", (COMPLETED, CANCELLED))}
	):
		return
	if not parts_done(claim):
		return
	claim.update(
		{
			"status": CLOSED,
			"resolution_date": now_datetime(),
			"resolved_by": frappe.session.user,
			"resolution_details": _("Every part went out; the last on {0} {1}.").format(
				_(doc.doctype), doc.name
			),
		}
	)
	claim.flags.ignore_permissions = True
	claim.save()


def parts_done(claim) -> bool:
	"""Whether the claim's `Add` parts are all done (`rule.parts_done`), with what the site says is invoiced and kept in
	stock."""
	rows = claim.get("parts") or []
	codes = {row.item_code for row in rows}
	stock_items = set(
		frappe.get_all(
			"Item", filters={"name": ("in", list(codes) or [""]), "is_stock_item": 1}, pluck="name"
		)
	)
	return rule.parts_done(rows, _invoiced(rows), stock_items)


def _invoiced(rows) -> set[str]:
	"""The part rows on a submitted Sales Invoice that is not a return."""
	names = [row.name for row in rows]
	lines = frappe.get_all(
		"Sales Invoice Item",
		filters={"warranty_claim_part": ("in", names or [""]), "docstatus": 1},
		fields=["warranty_claim_part", "parent"],
		parent_doctype=SALES_INVOICE,
	)
	returns = set(
		frappe.get_all(
			SALES_INVOICE,
			filters={"name": ("in", [line.parent for line in lines] or [""]), "is_return": 1},
			pluck="name",
		)
	)
	return {line.warranty_claim_part for line in lines if line.parent not in returns}


def on_shipment_gone(doc, method=None) -> None:
	"""The `on_cancel` hook of Delivery Note and Sales Invoice: a part row whose order line is no longer all delivered
	is not shipped any more. A return, and an invoice that moves no stock, shipped nothing. Then each claim of
	those rows that its parts closed may open again (`reopen_when_parts_undone`): an invoice that moves no stock
	may have closed it."""
	if doc.get("is_return"):
		return
	parts = parts_of(doc)
	if ships(doc):
		for part in parts:
			if not rule.is_shipped(*ordered_and_delivered(part)):
				frappe.db.set_value(
					PART, part, {"delivery_doctype": None, "delivery_name": None}, update_modified=False
				)
	for claim in dict.fromkeys(frappe.db.get_value(PART, part, "parent") for part in parts):
		if claim:
			reopen_when_parts_undone(claim, doc)


def reopen_when_parts_undone(claim_name: str, doc) -> None:
	"""Opens again a Closed claim that `close_when_parts_done` closed, now that its `Add` parts are no longer all done.
	A claim with a Fully Completed visit was closed by that visit, and stays Closed. The claim is saved as a person
	would open it in its form, with the system's rights, and its Issue, when Resolved, is open again
	(`claims.reopen_issue`)."""
	claim = frappe.get_doc(WARRANTY_CLAIM, claim_name)
	if claim.status != CLOSED or frappe.db.exists(
		TASK, {"warranty_claim": claim_name, "status": COMPLETED, "completion_status": FULLY_COMPLETED}
	):
		return
	if parts_done(claim):
		return
	claim.update({"status": "Open", "resolution_date": None, "resolved_by": None, "resolution_details": None})
	claim.flags.ignore_permissions = True
	claim.save()
	if claim.get("issue"):
		claims.reopen_issue(
			claim.issue,
			_(
				"Open again: {0} {1} is cancelled, so a part of its Warranty Claim, {2}, has not gone out."
			).format(_(doc.doctype), doc.name, claim_name),
		)


def ships(doc) -> bool:
	"""Whether the document takes goods out to the customer: a Delivery Note, or a Sales Invoice that updates stock,
	that is not a return."""
	if doc.get("is_return"):
		return False
	return doc.doctype == DELIVERY_NOTE or bool(doc.get("update_stock"))


def parts_of(doc) -> list[str]:
	"""The part rows the document's lines came from, each once, in line order."""
	return list(
		dict.fromkeys(
			row.warranty_claim_part for row in doc.get("items") or [] if row.get("warranty_claim_part")
		)
	)


def ordered_and_delivered(part: str) -> tuple[float, float]:
	"""The quantity of the part row's Sales Order line and how much of it is delivered. A row with no order line has
	nothing ordered."""
	line = frappe.db.get_value(PART, part, "sales_order_item")
	values = frappe.db.get_value("Sales Order Item", line, ["qty", "delivered_qty"]) if line else None
	return (flt(values[0]), flt(values[1])) if values else (0.0, 0.0)


def refresh_claim_links(claim_name: str, gone: str | None = None) -> None:
	"""Writes on the claim the newest live Sales Order it has, unless the one it names is live, and on each part row the
	line of a live Sales Order that holds it. `gone` is an order that is being deleted: it is still in the database."""
	if not frappe.db.exists(WARRANTY_CLAIM, claim_name):
		return
	parts = frappe.get_all(PART, filters={"parent": claim_name}, pluck="name", parent_doctype=WARRANTY_CLAIM)
	lines = {}
	for line in frappe.get_all(
		"Sales Order Item",
		filters={
			"warranty_claim_part": ("in", parts or [""]),
			"docstatus": ("<", 2),
			"parent": ("!=", gone or ""),
		},
		fields=["name", "warranty_claim_part"],
		order_by="creation asc",
		parent_doctype=SALES_ORDER,
	):
		lines[line.warranty_claim_part] = line.name
	parts_changed = False
	for part in parts:
		if frappe.db.get_value(PART, part, "sales_order_item") != lines.get(part):
			frappe.db.set_value(PART, part, "sales_order_item", lines.get(part), update_modified=False)
			parts_changed = True
	current = frappe.db.get_value(WARRANTY_CLAIM, claim_name, "sales_order")
	if not (current and current != gone and is_live(SALES_ORDER, current)):
		orders = frappe.get_all(
			SALES_ORDER,
			filters={"warranty_claim": claim_name, "docstatus": ("<", 2), "name": ("!=", gone or "")},
			order_by="creation desc",
			limit=1,
			pluck="name",
		)
		newest = orders[0] if orders else None
		if newest != current:
			# Writing the claim moves its `modified`, as `_touch` does.
			frappe.db.set_value(WARRANTY_CLAIM, claim_name, "sales_order", newest)
			return
	if parts_changed:
		_touch(claim_name)


def set_warranty_expense_account(doc, method=None) -> None:
	"""The `validate` hook of Delivery Note and Sales Invoice: a free line under the warranty (rate 0) posts its cost to
	the Company's Warranty Expense Account. Without one, the line keeps the default expense account, and a message says so."""
	free = [row for row in doc.get("items") or [] if row.get("given_under_warranty") and not flt(row.rate)]
	if not free:
		return
	account = frappe.get_cached_value("Company", doc.company, "warranty_expense_account")
	if not account:
		frappe.msgprint(
			_(
				"{0} has no Warranty Expense Account. The cost of the free lines goes to their default expense account."
			).format(doc.company),
			indicator="orange",
			alert=True,
		)
		return
	for row in free:
		row.expense_account = account


def _claim(name: str, creating: str | None = None):
	"""The claim, if the user may read it (and create `creating`), and it is not Cancelled."""
	claim = frappe.get_doc(WARRANTY_CLAIM, name)
	claim.check_permission("read")
	if creating:
		frappe.has_permission(creating, "create", throw=True)
		if claim.status == CANCELLED:
			frappe.throw(_("{0} is Cancelled.").format(claim.name))
	return claim


def _setting(fieldname: str) -> str | None:
	return frappe.db.get_single_value(SUPPORT_SETTINGS, fieldname) or None


def _touch(claim_name: str) -> None:
	"""Moves the claim's `modified`, so a form that was open before shows the "document has been modified" notice
	instead of saving old values over what a button wrote."""
	frappe.db.set_value(WARRANTY_CLAIM, claim_name, "modified", frappe.utils.now(), update_modified=False)  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start


def _held(claim) -> dict[str, tuple[str, str]]:
	"""The part rows that sit on a live Quotation or Sales Order, with the document that holds each. A cancelled document,
	and a Quotation that is Lost or Expired, hold nothing."""
	names = [row.name for row in claim.get("parts")]
	held: dict[str, tuple[str, str]] = {}
	for doctype in (SALES_ORDER, QUOTATION):
		for line in frappe.get_all(
			f"{doctype} Item",
			filters={"warranty_claim_part": ("in", names or [""]), "docstatus": ("<", 2)},
			fields=["warranty_claim_part", "parent"],
			parent_doctype=doctype,
		):
			if (
				doctype == QUOTATION
				and frappe.db.get_value(QUOTATION, line.parent, "status") in LOST_QUOTATION
			):
				continue
			held.setdefault(line.warranty_claim_part, (doctype, line.parent))
	return held


def _received(claim) -> set[str]:
	return {row.name for row in claim.get("parts") if is_live(STOCK_ENTRY, row.stock_entry)}


def _in_stock(claim) -> set[str]:
	"""The part rows whose Stock Entry took them in and is submitted."""
	return {
		row.name
		for row in claim.get("parts")
		if row.stock_entry and frappe.db.get_value(STOCK_ENTRY, row.stock_entry, "docstatus") == 1
	}


def _gone_out(claim) -> set[str]:
	"""The part rows whose scrap or supplier return is live."""
	return {row.name for row in claim.get("parts") if is_live(row.sent_out_doctype, row.sent_out_name)}


def _parts_to_order(claim) -> list:
	held = _held(claim)
	rows = rule.to_order(claim.get("parts"), held)
	if not rows:
		if any(row.action == rule.ADD for row in claim.get("parts")):
			documents = sorted({name for _doctype, name in held.values()})
			frappe.throw(_("Every part of {0} is already on {1}.").format(claim.name, ", ".join(documents)))
		frappe.throw(_("{0} has no part to add yet. Add the parts first.").format(claim.name))
	return rows


def _selling_document(doctype: str, claim, rows: list):
	"""A Quotation or Sales Order, not saved, with a line per part row, priced by the ERP. A covered part is a free line."""
	today = nowdate()
	doc = frappe.new_doc(doctype)
	doc.update({"company": claim.company, "warranty_claim": claim.name, "transaction_date": today})
	if doctype == QUOTATION:
		doc.update({"quotation_to": "Customer", "party_name": claim.customer})
	else:
		doc.update({"customer": claim.customer, "delivery_date": today})
	for row in rows:
		line = {
			"item_code": row.item_code,
			"qty": row.qty,
			"warehouse": row.warehouse,
			"warranty_claim_part": row.name,
			"given_under_warranty": int(bool(row.covered)),
		}
		if doctype == SALES_ORDER:
			line["delivery_date"] = today
		doc.append("items", line)
	doc.run_method("set_missing_values")
	for line in doc.items:
		if line.given_under_warranty:
			line.discount_percentage = 100
			line.rate = 0
	doc.run_method("calculate_taxes_and_totals")
	return doc


def priced_parts(claim) -> list[PricedPart]:
	"""Each Add row: what it bills, in the company's currency, as the Sales Order would price it, and what the part
	costs in stock."""
	rows = [row for row in claim.get("parts") if row.action == rule.ADD]
	if not rows:
		return []
	order = _selling_document(SALES_ORDER, claim, rows)
	return [
		PricedPart(
			covered=bool(row.covered),
			amount=flt(line.base_net_amount),
			cost=flt(row.qty) * _unit_cost(row),
		)
		for row, line in zip(rows, order.items, strict=True)
	]


def _unit_cost(part) -> float:
	"""What one part costs in stock: the valuation rate of the warehouse that has most of it (the row's warehouse, when
	it names one), else the Item's own valuation rate or last purchase rate."""
	filters = {"item_code": part.item_code}
	if part.warehouse:
		filters["warehouse"] = part.warehouse
	bins = frappe.get_all(
		"Bin", filters=filters, fields=["valuation_rate"], order_by="actual_qty desc", limit=1
	)
	if bins and bins[0].valuation_rate:
		return flt(bins[0].valuation_rate)
	rates = frappe.db.get_value("Item", part.item_code, ["valuation_rate", "last_purchase_rate"]) or (0, 0)
	return flt(rates[0] or rates[1])


def _time_rows(claim_name: str, unbilled_only: bool = False) -> list:
	"""The billable rows of the submitted Timesheets on the claim's visits (Tasks)."""
	tasks = frappe.get_all(TASK, filters={"warranty_claim": claim_name}, pluck="name")
	if not tasks:
		return []
	filters = {"task": ("in", tasks), "is_billable": 1, "docstatus": 1}
	if unbilled_only:
		filters["sales_invoice"] = ("is", "not set")
	return frappe.get_all(
		TIME_ROW,
		filters=filters,
		fields=[
			"name",
			"parent",
			"from_time",
			"to_time",
			"billing_hours",
			"billing_amount",
			"activity_type",
			"description",
			"project_name",
		],
		order_by="from_time asc",
		parent_doctype="Timesheet",
	)


def _orders_to_bill(claim_name: str) -> list[str]:
	"""The submitted Sales Orders of the claim that are not fully billed."""
	return frappe.get_all(
		SALES_ORDER,
		filters={"warranty_claim": claim_name, "docstatus": 1, "per_billed": ("<", 100)},
		order_by="creation asc",
		pluck="name",
	)


def _add_time(invoice, time_rows: list) -> None:
	"""The billable time on the invoice, as the ERP's own "Create Sales Invoice" on a Timesheet does it: each row in
	the invoice's `timesheets` table, and one line of the Labor Item with the hours and their average rate."""
	labor_item = _setting("labor_item")
	if not labor_item:
		frappe.throw(
			_(
				"Set the Labor Item in Support Settings: the invoice needs a service Item for the visits' time."
			)
		)
	labor = rule.labor_of(time_rows)
	for row in time_rows:
		invoice.append(
			"timesheets",
			{
				"time_sheet": row.parent,
				"timesheet_detail": row.name,
				"from_time": row.from_time,
				"to_time": row.to_time,
				"billing_hours": row.billing_hours,
				"billing_amount": row.billing_amount,
				"activity_type": row.activity_type,
				"description": row.description,
				"project_name": row.project_name,
			},
		)
	invoice.append("items", {"item_code": labor_item, "qty": labor.hours, "rate": labor.rate})
	invoice.run_method("calculate_billing_amount_for_timesheet")
