# License: MIT
"""Sends a Partner point's work to its partner, through the company hook `hub_erp_partner_send`
(docs/fulfillment-points.md).

A Partner point's work (an order's lines on the point) is ready for the partner when its stage becomes With partner:
the order is submitted and paid, not on hold, and its stock is reserved. Then the company's functions get the request,
as Medusa's fulfillment provider gets `createFulfillment`: `(sales_order, point, lines)`, with the Sales Order, the
Fulfillment Point (its `partner` is who does the work) and the work's lines that were not sent yet. Hub Core ships no
function and no partner integration. The partner later reports the tracking number, and the integration makes and
submits the Delivery Note, so the stock leaves then.

`orders.refresh_works` asks for this merged job when a Partner work is With partner and has lines not sent, and the
company has a function. The job runs after the save commits, so a function never holds up or rolls back the save.

A work is sent once. Each line stores the point it was sent to (`fulfillment_sent_to`), and that is saved before the
functions run, so a re-save, a later stage refresh, a function that fails or a worker that dies never sends it again.
A line moved to another Partner point is sent to that point. A function that fails goes to the Error Log, on the order.
"""

import frappe

from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT
from hub_erp.shipping.orders import (
	LINE_STAGE_FIELD,
	SALES_ORDER,
	SALES_ORDER_ITEM,
	SEND_HOOK,
	SENT_FIELD,
	unsent_lines,
	works_of,
)
from hub_erp.shipping.stage import WITH_PARTNER


def send_order(name: str, notes: list[str]) -> None:
	"""The merged job's work for one Sales Order: sends each of its works in With partner that has lines not sent."""
	functions = hook_functions(SEND_HOOK)
	if not functions:
		return

	order = frappe.get_doc(SALES_ORDER, name)
	if order.docstatus != 1:
		return

	for point, lines in works_of(order.get("items") or []).items():
		# The stage is the work's, so every line of the work has it.
		ready = [row for row in lines if row.get(LINE_STAGE_FIELD) == WITH_PARTNER]
		to_send = unsent_lines(point, ready)
		if to_send:
			send(functions, order, point, to_send)


def send(functions, order, point: str, lines: list) -> None:
	"""Marks the lines sent, and saves that, then gives the work to each function. Each function's own writes are
	saved when it ends, or undone when it fails."""
	for row in lines:
		frappe.db.set_value(SALES_ORDER_ITEM, row.name, SENT_FIELD, point, update_modified=False)

	frappe.db.commit()

	fulfillment_point = frappe.get_doc(FULFILLMENT_POINT, point)
	for function in functions:
		try:
			function(order, fulfillment_point, lines)
			frappe.db.commit()
		except Exception:  # noqa: BLE001 - one failing integration must not stop the others; the Error Log gets it
			frappe.db.rollback()
			frappe.log_error(
				title=f"Partner send failed for {order.name} to {point}",
				reference_doctype=SALES_ORDER,
				reference_name=order.name,
			)
			frappe.db.commit()
