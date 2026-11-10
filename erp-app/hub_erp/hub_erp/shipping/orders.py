# License: MIT
"""Keeps each Sales Order's ship queue stage (`ship_stage`), sort key (`ship_queue_order`) and last ship date
(`last_shipped_on`) up to date.

The stage is stored because the list cannot work it out: a list filter on a child table matches when any line
matches, never when every line is reserved, and a draft Delivery Note is another DocType. The hooks in `hooks.py`
work it out again whenever what it reads changes:

- Sales Order `on_change`: submit, cancel, Hold and Resume, a delivery that changes its status, a new priority;
- Delivery Note `on_change` and `after_delete`: a draft made or deleted (Picking), a delivery submitted or cancelled;
- Stock Reservation Entry `on_change`: stock reserved, delivered or unreserved;
- Payment Request and Payment Entry `on_change`: a pay link paid, or a payment entered by hand, or either one cancelled,
  against the order or against its Sales Invoice (the order's paid state is what Awaiting payment reads). ERPNext
  updates the order's Advance Payment Status and advance paid, and the invoice's outstanding, without saving them, so
  the Sales Order's and the Sales Invoice's own `on_change` never run for them;
- Sales Invoice `on_change`: an invoice of the order submitted or cancelled.

The last ship date is the posting date of the order's latest submitted Delivery Note. The "Shipped (7 days)" tab
counts from it, not from `modified`, so an edit or an invoice on an old order does not bring it back.

The values are written with `frappe.db.set_value`, which runs no hooks, so writing them starts nothing again.
"""

import frappe
from frappe.utils import flt

from hub_erp.shipping.exclusions import left_out_of_queue
from hub_erp.shipping.settings import part_shipments_allowed
from hub_erp.shipping.stage import NOT_IN_QUEUE, queue_order, ship_stage
from hub_erp.shipping.types.order_line import OrderLine
from hub_erp.shipping.types.order_state import OrderState

SALES_ORDER = "Sales Order"
PAYMENT_ENTRY = "Payment Entry"
SALES_INVOICE = "Sales Invoice"
STAGE_FIELD = "ship_stage"
ORDER_FIELD = "ship_queue_order"
PRIORITY_FIELD = "ship_priority"
SHIPPED_ON_FIELD = "last_shipped_on"
# The Sales Order header values `order_state` reads.
STATE_FIELDS = (
	"docstatus",
	"status",
	"per_delivered",
	"grand_total",
	"rounded_total",
	"payment_terms_template",
	"advance_payment_status",
	"advance_paid",
)


def is_stock_item(item_code: str) -> bool:
	return bool(frappe.get_cached_value("Item", item_code, "is_stock_item"))


def order_state(name: str, order: dict) -> OrderState:
	"""What `ship_stage` reads, from the order's header values `order` and its lines in the database."""
	rows = frappe.get_all(
		"Sales Order Item",
		filters={"parent": name, "parenttype": SALES_ORDER},
		fields=[
			"item_code",
			"stock_qty",
			"delivered_qty",
			"conversion_factor",
			"stock_reserved_qty",
			"delivered_by_supplier",
		],
	)
	lines = tuple(
		OrderLine(
			pending_qty=flt(row.stock_qty) - flt(row.delivered_qty) * (flt(row.conversion_factor) or 1),
			reserved_qty=flt(row.stock_reserved_qty),
		)
		for row in rows
		if not row.delivered_by_supplier and is_stock_item(row.item_code)
	)
	has_draft = bool(frappe.db.exists("Delivery Note Item", {"against_sales_order": name, "docstatus": 0}))
	invoices = frappe.get_all(
		SALES_INVOICE,
		filters=[
			["Sales Invoice Item", "sales_order", "=", name],
			["docstatus", "=", 1],
			["is_return", "=", 0],
		],
		fields=["name", "grand_total", "rounded_total", "outstanding_amount"],
		distinct=True,
	)
	return OrderState(
		docstatus=int(order.docstatus or 0),
		status=order.status or "",
		per_delivered=flt(order.per_delivered),
		has_draft_delivery=has_draft,
		lines=lines,
		grand_total=flt(order.grand_total),
		rounded_total=flt(order.rounded_total),
		has_payment_terms=bool(order.payment_terms_template),
		advance_payment_status=order.advance_payment_status or "",
		advance_paid=flt(order.advance_paid),
		invoiced_total=sum(flt(row.rounded_total) or flt(row.grand_total) for row in invoices),
		invoiced_outstanding=sum(flt(row.outstanding_amount) for row in invoices),
	)


def last_shipped_on(name: str):
	"""The posting date of the order's latest submitted Delivery Note, or None."""
	dates = frappe.get_all(
		"Delivery Note",
		filters=[["Delivery Note Item", "against_sales_order", "=", name], ["docstatus", "=", 1]],
		pluck="posting_date",
		order_by="posting_date desc",
		limit=1,
	)
	return dates[0] if dates else None


def refresh_order(name: str, part_shipments: bool | None = None) -> str:
	"""Works out the order's stage, sort key and last ship date, stores them when they changed, and returns the stage.

	An order a company function leaves out (`exclusions.py`) is stored as not in the queue, at any stage."""
	order = frappe.db.get_value(
		SALES_ORDER,
		name,
		[
			*STATE_FIELDS,
			"delivery_date",
			PRIORITY_FIELD,
			STAGE_FIELD,
			ORDER_FIELD,
			SHIPPED_ON_FIELD,
		],
		as_dict=True,
	)
	if not order:
		return NOT_IN_QUEUE
	if part_shipments is None:
		part_shipments = part_shipments_allowed()

	state = order_state(name, order)
	stage = NOT_IN_QUEUE if left_out_of_queue(name, state) else ship_stage(state, part_shipments)

	key = queue_order(bool(order.get(PRIORITY_FIELD)), order.delivery_date, name) if stage else ""
	shipped_on = last_shipped_on(name)
	stored = (
		order.get(STAGE_FIELD) or "",
		order.get(ORDER_FIELD) or "",
		str(order.get(SHIPPED_ON_FIELD) or ""),
	)
	if stored != (stage, key, str(shipped_on or "")):
		frappe.db.set_value(
			SALES_ORDER,
			name,
			{STAGE_FIELD: stage, ORDER_FIELD: key, SHIPPED_ON_FIELD: shipped_on},
			update_modified=False,
		)
	return stage


def refresh_orders(names) -> None:
	part_shipments = part_shipments_allowed()
	for name in dict.fromkeys(name for name in names if name):
		refresh_order(name, part_shipments)


def refresh_open_orders() -> None:
	"""Every submitted order that may be in the queue: after a new rule, and once when the fields are made."""
	refresh_orders(
		frappe.get_all(
			SALES_ORDER,
			filters={"docstatus": 1, "status": ("not in", ("Closed", "Completed"))},
			pluck="name",
		)
	)


def on_sales_order_change(doc, method=None) -> None:
	"""Sales Order `on_change`. A draft that was never in the queue needs no reads."""
	if doc.docstatus == 0 and not doc.get(STAGE_FIELD):
		return
	refresh_order(doc.name)


def on_delivery_note_change(doc, method=None) -> None:
	"""Delivery Note `on_change` and `after_delete`: the orders of its lines, and of lines a save took out."""
	names = [row.against_sales_order for row in doc.get("items") or []]
	before = doc.get_doc_before_save() if method == "on_change" else None
	if before is not None:
		names += [row.against_sales_order for row in before.get("items") or []]
	refresh_orders(names)


def on_payment_change(doc, method=None) -> None:
	"""Payment Request and Payment Entry `on_change`: the Sales Orders it is against, and the orders of the Sales
	Invoices it is against."""
	if doc.doctype == PAYMENT_ENTRY:
		references = [(row.reference_doctype, row.reference_name) for row in doc.get("references") or []]
	else:
		references = [(doc.reference_doctype, doc.reference_name)]

	names = [name for doctype, name in references if doctype == SALES_ORDER]
	invoices = [name for doctype, name in references if doctype == SALES_INVOICE and name]
	if invoices:
		names += frappe.get_all(
			"Sales Invoice Item",
			filters={"parent": ("in", invoices), "parenttype": SALES_INVOICE},
			pluck="sales_order",
		)

	refresh_orders(names)


def on_sales_invoice_change(doc, method=None) -> None:
	"""Sales Invoice `on_change`: the orders of its lines."""
	refresh_orders(row.sales_order for row in doc.get("items") or [])


def on_reservation_change(doc, method=None) -> None:
	"""Stock Reservation Entry `on_change`."""
	if doc.voucher_type == SALES_ORDER and doc.voucher_no:
		refresh_order(doc.voucher_no)
