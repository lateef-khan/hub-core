# License: MIT
"""Keeps each Sales Order's ship queue stage (`ship_stage`) and sort key (`ship_queue_order`) up to date.

The stage is stored because the list cannot work it out: a list filter on a child table matches when any line
matches, never when every line is reserved, and a draft Delivery Note is another DocType. The hooks in `hooks.py`
work it out again whenever what it reads changes:

- Sales Order `on_change`: submit, cancel, Hold and Resume, a delivery that changes its status, a new priority;
- Delivery Note `on_change` and `after_delete`: a draft made or deleted (Picking), a delivery submitted or cancelled;
- Stock Reservation Entry `on_change`: stock reserved, delivered or unreserved.

The values are written with `frappe.db.set_value`, which runs no hooks, so writing them starts nothing again.
"""

import frappe
from frappe.utils import flt

from hub_erp.shipping.settings import part_shipments_allowed
from hub_erp.shipping.stage import NOT_IN_QUEUE, queue_order, ship_stage
from hub_erp.shipping.types.order_line import OrderLine
from hub_erp.shipping.types.order_state import OrderState

SALES_ORDER = "Sales Order"
STAGE_FIELD = "ship_stage"
ORDER_FIELD = "ship_queue_order"
PRIORITY_FIELD = "ship_priority"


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
	return OrderState(
		docstatus=int(order.docstatus or 0),
		status=order.status or "",
		per_delivered=flt(order.per_delivered),
		has_draft_delivery=has_draft,
		lines=lines,
	)


def refresh_order(name: str, part_shipments: bool | None = None) -> str:
	"""Works out the order's stage and sort key, stores them when they changed, and returns the stage."""
	order = frappe.db.get_value(
		SALES_ORDER,
		name,
		["docstatus", "status", "per_delivered", "delivery_date", PRIORITY_FIELD, STAGE_FIELD, ORDER_FIELD],
		as_dict=True,
	)
	if not order:
		return NOT_IN_QUEUE
	if part_shipments is None:
		part_shipments = part_shipments_allowed()
	stage = ship_stage(order_state(name, order), part_shipments)
	key = queue_order(bool(order.get(PRIORITY_FIELD)), order.delivery_date, name) if stage else ""
	if (order.get(STAGE_FIELD) or "") != stage or (order.get(ORDER_FIELD) or "") != key:
		frappe.db.set_value(SALES_ORDER, name, {STAGE_FIELD: stage, ORDER_FIELD: key}, update_modified=False)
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


def on_reservation_change(doc, method=None) -> None:
	"""Stock Reservation Entry `on_change`."""
	if doc.voucher_type == SALES_ORDER and doc.voucher_no:
		refresh_order(doc.voucher_no)
