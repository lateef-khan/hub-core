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

from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.merged_jobs import run_soon
from hub_erp.shipping.fulfillment_points import POINT_FIELD, point_type
from hub_erp.shipping.settings import part_shipments_allowed
from hub_erp.shipping.stage import (
	PICKUP,
	TOLERANCE,
	WITH_PARTNER,
	order_stage,
	queue_order,
	ship_stage,
	stage_for_type,
)
from hub_erp.shipping.types.order_line import OrderLine
from hub_erp.shipping.types.order_state import OrderState

SALES_ORDER = "Sales Order"
SALES_ORDER_ITEM = "Sales Order Item"
DELIVERY_NOTE = "Delivery Note"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
PAYMENT_ENTRY = "Payment Entry"
SALES_INVOICE = "Sales Invoice"
STAGE_FIELD = "ship_stage"
ORDER_FIELD = "ship_queue_order"
PRIORITY_FIELD = "ship_priority"
SHIPPED_ON_FIELD = "last_shipped_on"
# Set on a draft Delivery Note that waits for Hand over: the pick sheet of a Pickup point's work (`actions.py`).
HAND_OVER_FIELD = "ship_queue_hand_over"
# A line's stage and last ship date: those of its work. They are not named as the order's, because Frappe's list puts a
# filter into the order's filter box of the same name, even a filter on a line.
LINE_STAGE_FIELD = "fulfillment_stage"
LINE_SHIPPED_ON_FIELD = "fulfillment_shipped_on"
# The company hook that sends a Partner point's work to its partner, the merged job that calls it (`partner_send.py`),
# and the line field that says which point the line was sent to.
SEND_HOOK = "hub_erp_partner_send"
SEND_JOB = "hub_erp.shipping.partner_send.send_order"
SEND_QUEUE = "long"
SENT_FIELD = "fulfillment_sent_to"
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


def order_lines(name: str) -> list:
	"""Every line of the order, with what the stage reads and what was last stored on it."""
	return frappe.get_all(
		SALES_ORDER_ITEM,
		filters={"parent": name, "parenttype": SALES_ORDER},
		fields=[
			"name",
			"item_code",
			"qty",
			"stock_qty",
			"delivered_qty",
			"conversion_factor",
			"stock_reserved_qty",
			"delivered_by_supplier",
			POINT_FIELD,
			LINE_STAGE_FIELD,
			LINE_SHIPPED_ON_FIELD,
			SENT_FIELD,
		],
	)


def stock_lines(rows) -> tuple[OrderLine, ...]:
	"""The lines we ship from stock: not drop shipped by a supplier, and a stock item."""
	return tuple(
		OrderLine(
			pending_qty=flt(row.stock_qty) - flt(row.delivered_qty) * (flt(row.conversion_factor) or 1),
			reserved_qty=flt(row.stock_reserved_qty),
		)
		for row in rows
		if not row.delivered_by_supplier and is_stock_item(row.item_code)
	)


def invoice_totals(name: str) -> tuple[float, float]:
	"""What the order's submitted Sales Invoices, returns left out, bill and still owe."""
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
	return (
		sum(flt(row.rounded_total) or flt(row.grand_total) for row in invoices),
		sum(flt(row.outstanding_amount) for row in invoices),
	)


def state_of(order: dict, lines, per_delivered: float, has_draft: bool, invoiced: tuple[float, float]):
	invoiced_total, invoiced_outstanding = invoiced
	return OrderState(
		docstatus=int(order.docstatus or 0),
		status=order.status or "",
		per_delivered=per_delivered,
		has_draft_delivery=has_draft,
		lines=lines,
		grand_total=flt(order.grand_total),
		rounded_total=flt(order.rounded_total),
		has_payment_terms=bool(order.payment_terms_template),
		advance_payment_status=order.advance_payment_status or "",
		advance_paid=flt(order.advance_paid),
		invoiced_total=invoiced_total,
		invoiced_outstanding=invoiced_outstanding,
	)


def order_state(name: str, order: dict) -> OrderState:
	"""What `ship_stage` reads for the whole order, from its header values `order` and its lines in the database."""
	has_draft = bool(frappe.db.exists(DELIVERY_NOTE_ITEM, {"against_sales_order": name, "docstatus": 0}))
	return state_of(
		order, stock_lines(order_lines(name)), flt(order.per_delivered), has_draft, invoice_totals(name)
	)


def delivered_percent(rows) -> float:
	"""How much of the lines is delivered, as ERPNext works out a Sales Order's `per_delivered` from its lines."""
	ordered = sum(abs(flt(row.qty)) for row in rows)
	if ordered <= 0:
		return 0.0

	return sum(min(abs(flt(row.delivered_qty)), abs(flt(row.qty))) for row in rows) / ordered * 100


def unsent_lines(point: str, lines: list) -> list:
	"""The lines of the point's work that were not sent to it yet. A drop ship line is left out: its supplier ships
	it, not the partner."""
	return [row for row in lines if row.get(SENT_FIELD) != point and not row.get("delivered_by_supplier")]


def works_of(rows) -> dict[str, list]:
	"""The order's lines by point, in the order the points first come. A line with no point is the work of ""."""
	works: dict[str, list] = {}
	for row in rows:
		works.setdefault(row.get(POINT_FIELD) or "", []).append(row)

	return works


def holds(lines: list, so_details: list) -> bool:
	"""True when one of the Delivery Note lines `so_details` is of one of `lines`. A note line with no order line
	cannot be told apart, so it counts for every work."""
	names = {row.name for row in lines}
	return any(not so_detail or so_detail in names for so_detail in so_details)


def ship_dates(name: str) -> dict[str, list]:
	"""The posting date of each submitted Delivery Note of the order, with the order lines it ships."""
	rows = frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": name, "docstatus": 1, "parenttype": DELIVERY_NOTE},
		fields=["parent", "so_detail"],
	)
	if not rows:
		return {}

	notes = frappe.get_all(
		DELIVERY_NOTE,
		filters={"name": ("in", sorted({row.parent for row in rows}))},
		fields=["name", "posting_date"],
	)
	dates = {note.name: note.posting_date for note in notes}
	shipped: dict = {}
	for row in rows:
		shipped.setdefault(dates.get(row.parent), []).append(row.so_detail)

	return shipped


def last_shipped_on(shipped: dict, lines: list):
	"""The posting date of the latest submitted Delivery Note with one of `lines`, or None."""
	dates = [date for date, so_details in shipped.items() if date and holds(lines, so_details)]
	return max(dates) if dates else None


def draft_rows(name: str) -> list:
	"""The lines of the order's draft Delivery Notes, with what was scanned into each."""
	return frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": name, "docstatus": 0},
		fields=["parent", "so_detail", "item_code", "stock_qty", "scanned_qty"],
	)


def waiting_notes(rows: list) -> set[str]:
	"""Which of the draft notes of `rows` are marked for hand-over."""
	notes = sorted({row.parent for row in rows})
	if not notes:
		return set()

	return set(
		frappe.get_all(DELIVERY_NOTE, filters={"name": ("in", notes), HAND_OVER_FIELD: 1}, pluck="name")
	)


def is_packed(lines: list, rows: list, waiting: set[str]) -> bool:
	"""True when the work has a draft Delivery Note and every draft note that holds its lines (`rows`) waits for
	hand-over (`waiting`) with every stock line of the work scanned: it is picked and packed, so a Pickup point shows it
	as Ready for pickup."""
	names = {row.name for row in lines}
	mine = [row for row in rows if row.so_detail in names]
	return (
		bool(mine)
		and all(row.parent in waiting for row in mine)
		and all(
			flt(row.scanned_qty) >= flt(row.stock_qty) - TOLERANCE
			for row in mine
			if is_stock_item(row.item_code)
		)
	)


def refresh_works(name: str, part_shipments: bool | None = None) -> dict[str, str]:
	"""Works out the stage and last ship date of each work of the order (its lines for one point), and the order's own
	stage, sort key and last ship date. Stores those that changed. Returns each point's stage.

	One point's lines are one work: the stage rules (`stage.py`) run on them alone, with the order's own status and
	payment, and the point's type says how the stage shows (a Pickup work is Ready for pickup when its pick sheet is
	packed: see `is_packed`). Each line stores its work's stage and last ship date, which
	the point's tabs filter on (`layouts.py`). The order stores the stage of its least advanced work. A Partner work in
	With partner is sent to its partner (`ask_to_send`).
	"""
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
		return {}

	if part_shipments is None:
		part_shipments = part_shipments_allowed()

	rows = order_lines(name)
	works = works_of(rows)
	draft_lines = draft_rows(name)
	drafts = [row.so_detail for row in draft_lines]
	types = {point: point_type(point) for point in works}
	waiting = waiting_notes(draft_lines) if PICKUP in types.values() else set()
	shipped = ship_dates(name)
	invoiced = invoice_totals(name)
	stages = {}
	for point, lines in works.items():
		# With one work the order's own per_delivered is that work's.
		delivered = flt(order.per_delivered) if len(works) == 1 else delivered_percent(lines)
		state = state_of(order, stock_lines(lines), delivered, holds(lines, drafts), invoiced)
		packed = types[point] == PICKUP and is_packed(lines, draft_lines, waiting)
		stages[point] = stage_for_type(ship_stage(state, part_shipments), types[point], packed)
		store_line_values(lines, stages[point], last_shipped_on(shipped, lines))

	ask_to_send(name, works, stages)

	stage = order_stage(stages.values())
	key = queue_order(bool(order.get(PRIORITY_FIELD)), order.delivery_date, name) if stage else ""
	shipped_on = last_shipped_on(shipped, rows) if rows else None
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

	return stages


def ask_to_send(name: str, works: dict[str, list], stages: dict[str, str]) -> None:
	"""Asks for the partner send job (`partner_send.py`) for the order when one of its works is With partner and has
	lines not sent to its point, and the company has a send function. With part shipments a partly reserved Partner work
	is With partner too, so the partner gets its lines then. Only a Partner point's work is ever With partner."""
	ready = any(
		stages[point] == WITH_PARTNER and unsent_lines(point, lines) for point, lines in works.items()
	)
	if ready and hook_functions(SEND_HOOK):
		run_soon(SEND_JOB, [name], SEND_QUEUE)


def store_line_values(lines: list, stage: str, shipped_on) -> None:
	for row in lines:
		if (row.get(LINE_STAGE_FIELD) or "", str(row.get(LINE_SHIPPED_ON_FIELD) or "")) != (
			stage,
			str(shipped_on or ""),
		):
			frappe.db.set_value(
				SALES_ORDER_ITEM,
				row.name,
				{LINE_STAGE_FIELD: stage, LINE_SHIPPED_ON_FIELD: shipped_on},
				update_modified=False,
			)


def refresh_order(name: str, part_shipments: bool | None = None) -> str:
	"""Refreshes the order (`refresh_works`) and returns its own stage."""
	return order_stage(refresh_works(name, part_shipments).values())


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


def refresh_point_orders(point: str) -> None:
	"""The open orders with a line on the point: after the point changes type (`fulfillment_points.on_type_change`)."""
	refresh_orders(
		frappe.get_all(
			SALES_ORDER,
			filters=[
				[SALES_ORDER, "docstatus", "=", 1],
				[SALES_ORDER, "status", "not in", ("Closed", "Completed")],
				[SALES_ORDER_ITEM, POINT_FIELD, "=", point],
			],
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
