# License: MIT
"""Sends a Partner point's work to its partner, and cancels it there, through the company hooks
`hub_erp_partner_send` and `hub_erp_partner_cancel` (docs/fulfillment-points.md).

The model is Shopify's fulfillment request and Medusa's fulfillment provider. A **request** is some lines of one order
on one Partner point under one reference (`PREQ-00001`), which an integration gives the partner as its order's
reference. Hub Core ships no function and no partner integration; with no send function nothing is sent.

- **Where it lasts.** Where a request stands (Queued, Sent, Send failed, Refused, Cancelling, Cancelled, Cancel failed,
  Cancel refused) is on its lines: the Sales Order Item fields `fulfillment_partner_request` (the reference) and
  `fulfillment_partner_status`, which last as long as the order. Each call to the partner, a send or a cancel, is a
  Frappe **Integration Request**: service "Partner send" or "Partner cancel", the reference as its Request ID, the order
  as its reference document, the point, partner and lines in its data, and its status (Queued, Completed, Failed,
  Cancelled), tries and error. Frappe clears an Integration Request after 90 days (Log Settings); nothing here needs an
  old one, and a call whose log is gone gets a new one under the same reference.
- **Send.** A line goes to the partner when its work is With partner (the order is submitted and paid, not on hold)
  and the line's own stock is all reserved: a stock line, not drop shipped, with something left to ship. With part
  shipments, a line still short waits, and goes in a later request of its own once it is reserved. The stage refresh
  (`orders.refresh_works`) asks for the order's merged job (`ask_to_send`); the job gives the lines a reference, makes
  the send call, saves that, then calls the send functions. So a save never waits for the partner, and a line with a
  reference is not sent again by a re-save or a later refresh.
- **The functions.** `(request, sales_order, point)`, in install order, where `request` is the Integration Request of
  the call. A function returns True when it took the request (the point's partner is its own), or None to leave it to
  the next one, as Medusa has one provider per option. It raises `PartnerRefused` when the partner said no; any other
  exception is a failure. Its own writes are undone when it raises. The reference stays the same across tries and on
  the cancel, so a request sent twice (an answer lost on the way back) is still one order there.
- **Retry.** A failed try goes to the Error Log, on the order, and the call is tried again by `retry_due` (every 10
  minutes) after 10, 20, 40, 80 and 160 minutes: 6 tries in all, as Saleor's webhooks and OCA's queue_job stop after
  5 retries. Then a person uses **Send again** on the order, or **Retry** on the Integration Request, which also re-send
  a Refused request. No send is tried while the order is On Hold, Closed or not submitted; the call waits, with its
  tries kept, and goes when the order is back. Send again on a Cancelled request makes a new request of the lines it
  held that are still on its point, as the order has them now.
- **Cancel: the partner decides first** (captain's call, as Shopify and Medusa). An order with a request the partner
  may hold cannot be cancelled in ERPNext (`check_order_cancel`), and its held lines cannot be removed, changed in
  quantity or unit, or moved to another point (`check_held_lines`). A person uses **Cancel at partner** on the order:
  the cancel functions ask the partner, with the same retry. When the partner confirms, the request is Cancelled and
  the order can be cancelled. When it refuses (it has shipped), the request is Cancel refused and the order stays: the
  integration's Delivery Note comes as usual. A request the partner never took (Queued, Refused) is cancelled here at
  once, and an order cancel does that by itself. Only the partner's answer, through a cancel function, cancels a
  request it holds: a company that plugs in a send function plugs in a cancel function too, as a Medusa provider
  implements `cancelFulfillment`.
"""

import json

import frappe
from frappe import _
from frappe.model.naming import make_autoname
from frappe.utils import add_to_date, cint, flt, now_datetime

from hub_erp.integration_request.custom_fields import NEXT_TRY_FIELD, TRIES_FIELD
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.merged_jobs import run_soon
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, POINT_FIELD
from hub_erp.shipping.orders import (
	LINE_STAGE_FIELD,
	PARTNER_STATUS_FIELD,
	REQUEST_FIELD,
	SALES_ORDER,
	SALES_ORDER_ITEM,
	is_stock_item,
	order_lines,
	works_of,
)
from hub_erp.shipping.stage import TOLERANCE, WITH_PARTNER
from hub_erp.shipping.types.partner_refused import PartnerRefused

INTEGRATION_REQUEST = "Integration Request"
SEND_SERVICE = "Partner send"
CANCEL_SERVICE = "Partner cancel"
SEND_HOOK = "hub_erp_partner_send"
CANCEL_HOOK = "hub_erp_partner_cancel"
ORDER_JOB = "hub_erp.shipping.partner_send.send_order"
CALL_JOB = "hub_erp.shipping.partner_send.run_call"
QUEUE = "long"
SAVEPOINT = "hub_erp_partner_send"
# The series of the references; a partner sees them, so they read as a request number.
REFERENCE_SERIES = "PREQ-.#####"
# ERPNext's Sales Order statuses in which nothing is sent to the partner.
NOT_SENDING = ("On Hold", "Closed")

# Where a request stands, on its lines.
QUEUED = "Queued"
SENT = "Sent"
SEND_FAILED = "Send failed"
REFUSED = "Refused"
CANCELLING = "Cancelling"
CANCELLED = "Cancelled"
CANCEL_FAILED = "Cancel failed"
CANCEL_REFUSED = "Cancel refused"
STATUSES = (QUEUED, SENT, SEND_FAILED, REFUSED, CANCELLING, CANCELLED, CANCEL_FAILED, CANCEL_REFUSED)
# The partner may hold these: a failed send may have reached it before its answer was lost. A cancel asks the partner.
MAY_HOLD = (SENT, SEND_FAILED, CANCEL_FAILED, CANCEL_REFUSED)
# The partner never took these: a cancel needs no call.
NEVER_TAKEN = (QUEUED, REFUSED)

# Integration Request's own statuses for a call: it waits, went through, failed, or was called off.
CALL_QUEUED = "Queued"
CALL_DONE = "Completed"
CALL_FAILED = "Failed"
CALL_OFF = "Cancelled"

# Each kind of call: its hook, and where the request stands while it waits, when the partner took it, when the partner
# refused it, and when a try failed.
SERVICES = {
	SEND_SERVICE: (SEND_HOOK, QUEUED, SENT, REFUSED, SEND_FAILED),
	CANCEL_SERVICE: (CANCEL_HOOK, CANCELLING, CANCELLED, CANCEL_REFUSED, CANCEL_FAILED),
}
# Tries in all, the first included; the wait after the first failure, doubled after each later one.
TRIES = 6
FIRST_WAIT_MINUTES = 10

CALL_FIELDS = [
	"name",
	"status",
	"integration_request_service",
	"request_id",
	"reference_docname",
	TRIES_FIELD,
	NEXT_TRY_FIELD,
]


def ask_to_send(name: str, works: dict[str, list], stages: dict[str, str]) -> None:
	"""From `orders.refresh_works`: asks for the order's send job when a work is With partner and has a line to send,
	and the company has a send function."""
	partner_works = [lines for point, lines in works.items() if stages.get(point) == WITH_PARTNER]
	if not partner_works or not hook_functions(SEND_HOOK):
		return

	if any(lines_to_send(lines) for lines in partner_works):
		run_soon(ORDER_JOB, [name], QUEUE)


def send_order(name: str, notes: list[str]) -> None:
	"""The merged job's work for one Sales Order: one new request for the lines to send of each work in With partner,
	saved with its lines linked, then sent."""
	if not hook_functions(SEND_HOOK) or not order_sends(name):
		return

	for point, lines in works_of(order_lines(name)).items():
		to_send = lines_to_send(with_partner(lines))
		if to_send:
			_reference, call = make_request(name, point, to_send)
			run_call(call, [])


def order_sends(name: str) -> bool:
	"""True while the order is submitted and not On Hold or Closed: only then does a request go to the partner."""
	order = frappe.db.get_value(SALES_ORDER, name, ["docstatus", "status"], as_dict=True)
	return bool(order) and order.docstatus == 1 and order.status not in NOT_SENDING


def with_partner(lines: list) -> list:
	# The stage is the work's, so every line of the work has it.
	return [row for row in lines if row.get(LINE_STAGE_FIELD) == WITH_PARTNER]


def lines_to_send(lines: list) -> list:
	"""The lines that go in a new request: reserved (`is_reserved`), and with no request. A line whose request was
	cancelled keeps it and waits for Send again (`send_again`); one moved to another point leaves it
	(`check_held_lines`)."""
	return [row for row in lines if is_reserved(row) and not row.get(REQUEST_FIELD)]


def is_reserved(row) -> bool:
	"""True for a stock line the partner ships (not drop shipped by a supplier) with something left to ship, all of it
	reserved."""
	if row.get("delivered_by_supplier") or not is_stock_item(row.item_code):
		return False

	pending = flt(row.stock_qty) - flt(row.delivered_qty) * (flt(row.conversion_factor) or 1)
	return pending > TOLERANCE and flt(row.stock_reserved_qty) >= pending - TOLERANCE


def make_request(name: str, point: str, lines: list) -> tuple[str, str]:
	"""A new Queued request for the lines, which get its reference, and its send call. Saved before anything is sent,
	so a send that dies leaves the call to try again, not lines with none. Returns the reference and the call."""
	reference = make_autoname(REFERENCE_SERIES)
	call = new_call(SEND_SERVICE, reference, name, point, lines)
	for row in lines:
		frappe.db.set_value(
			SALES_ORDER_ITEM,
			row.name,
			{REQUEST_FIELD: reference, PARTNER_STATUS_FIELD: QUEUED},
			update_modified=False,
		)

	frappe.db.commit()
	return reference, call


def new_call(service: str, reference: str, name: str, point: str, lines: list) -> str:
	"""A Queued Integration Request for a call of the request `reference` of order `name`, with the lines in its data.
	A line's quantity is what is left to ship on it."""
	partner = frappe.db.get_value(FULFILLMENT_POINT, point, "partner")
	data = {
		"fulfillment_point": point,
		"partner": partner,
		"lines": [
			{
				"sales_order_item": row.name,
				"item_code": row.item_code,
				"qty": flt(row.qty) - flt(row.delivered_qty),
				"uom": row.uom,
			}
			for row in lines
		],
	}
	return (
		frappe.get_doc(
			{
				"doctype": INTEGRATION_REQUEST,
				"integration_request_service": service,
				"request_id": reference,
				"request_description": f"{point} ({partner})" if partner else point,
				"reference_doctype": SALES_ORDER,
				"reference_docname": name,
				"status": CALL_QUEUED,
				"data": json.dumps(data, indent=1),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def request_lines(name: str, reference: str) -> list:
	return [row for row in order_lines(name) if row.get(REQUEST_FIELD) == reference]


def request_status(name: str, reference: str) -> str | None:
	"""Where the request stands, as its lines say."""
	return frappe.db.get_value(
		SALES_ORDER_ITEM,
		{"parent": name, "parenttype": SALES_ORDER, REQUEST_FIELD: reference},
		PARTNER_STATUS_FIELD,
	)


def lock_calls(name: str, reference: str) -> None:
	"""Locks the request's calls, so a person waits for a job making one of them. The lock is on the calls, not on the
	order's lines, so the order is not held while the partner answers. Integration Request's index on `request_id`
	(`integration_request/custom_fields.py`) keeps it to this request's calls, not the whole table."""
	frappe.db.get_values(
		INTEGRATION_REQUEST,
		{"request_id": reference, "reference_doctype": SALES_ORDER, "reference_docname": name},
		"name",
		for_update=True,
	)


def set_status(name: str, reference: str, status: str) -> None:
	frappe.db.set_value(
		SALES_ORDER_ITEM,
		{"parent": name, "parenttype": SALES_ORDER, REQUEST_FIELD: reference},
		PARTNER_STATUS_FIELD,
		status,
		update_modified=False,
	)


def run_call(name: str, notes: list[str]) -> None:
	"""Makes the call (a send or a cancel) when it waits, or failed and its next try is due; anything else is left. The
	merged job's work for one Integration Request, and what `retry_due` asks for. A send waits, with no try counted,
	while the order does not send (`order_sends`)."""
	call = frappe.db.get_value(INTEGRATION_REQUEST, name, CALL_FIELDS, as_dict=True, for_update=True)
	if not call or call.integration_request_service not in SERVICES:
		return

	hook, waiting, _done, _refused, failure = SERVICES[call.integration_request_service]
	order_name, reference = call.reference_docname, call.request_id
	status = request_status(order_name, reference)
	due = call.status == CALL_QUEUED or (call.status == CALL_FAILED and call.get(NEXT_TRY_FIELD))
	if status not in (waiting, failure) or not due:
		return

	if hook == SEND_HOOK and not order_sends(order_name):
		return

	order = frappe.get_doc(SALES_ORDER, order_name)
	point = frappe.get_doc(FULFILLMENT_POINT, request_lines(order_name, reference)[0].get(POINT_FIELD))
	try_call(call, order, point)
	frappe.db.commit()


def try_call(call, order, point) -> None:
	"""One try of the call: the partner functions run, and the call and its lines get what came of it."""
	hook, _waiting, done, refused, failure = SERVICES[call.integration_request_service]
	reference = call.request_id
	tries = cint(call.get(TRIES_FIELD)) + 1

	try:
		took = call_functions(
			hook_functions(hook), frappe.get_doc(INTEGRATION_REQUEST, call.name), order, point
		)
	except PartnerRefused as refusal:
		store(call, refused, CALL_FAILED, tries, error=str(refusal))
		order.add_comment("Info", _("{0}: the partner said no: {1}").format(reference, refusal))
	except Exception as error:  # noqa: BLE001 - any failure of an integration is tried again; the Error Log gets it
		fail(call, failure, tries, str(error) or type(error).__name__, frappe.get_traceback())
	else:
		if took:
			store(call, done, CALL_DONE, tries)
		else:
			reason = _("No {0} function took partner {1}.").format(hook, point.partner or point.name)
			fail(call, failure, tries, reason, reason)


def call_functions(functions, request, order, point) -> bool:
	"""True when a function took the request. A function that raises has its own writes undone."""
	for function in functions:
		frappe.db.savepoint(SAVEPOINT)
		try:
			if function(request, order, point):
				return True
		except Exception:
			frappe.db.rollback(save_point=SAVEPOINT)
			raise

	return False


def fail(call, status: str, tries: int, error: str, details: str) -> None:
	"""A failed try: the Error Log gets it, on the order, and the call waits for its next try, or for a person after
	the last one."""
	wait = FIRST_WAIT_MINUTES * 2 ** (tries - 1)
	next_try = add_to_date(now_datetime(), minutes=wait) if tries < TRIES else None
	store(call, status, CALL_FAILED, tries, error=error, next_try_at=next_try)
	frappe.log_error(
		title=f"{call.integration_request_service} {call.request_id} for {call.reference_docname}: {status}",
		message=details,
		reference_doctype=SALES_ORDER,
		reference_name=call.reference_docname,
	)


def store(call, status: str, call_status: str, tries: int, error: str = "", next_try_at=None) -> None:
	"""The call's outcome on its Integration Request, and where the request stands on its lines."""
	frappe.db.set_value(
		INTEGRATION_REQUEST,
		call.name,
		{"status": call_status, TRIES_FIELD: tries, "error": error, NEXT_TRY_FIELD: next_try_at},
	)
	set_status(call.reference_docname, call.request_id, status)


def retry_due() -> None:
	"""Every 10 minutes (`scheduler_events`): the failed calls whose next try is due, and the calls left Queued for 10
	minutes, whose job was lost (a worker that died, a Redis that lost its list)."""
	now = now_datetime()
	services = ("in", tuple(SERVICES))
	names = frappe.get_all(
		INTEGRATION_REQUEST,
		filters={"integration_request_service": services, "status": CALL_FAILED, NEXT_TRY_FIELD: ("<=", now)},
		pluck="name",
		order_by=f"{NEXT_TRY_FIELD} asc",
	)
	names += frappe.get_all(
		INTEGRATION_REQUEST,
		filters={
			"integration_request_service": services,
			"status": CALL_QUEUED,
			"modified": ("<", add_to_date(now, minutes=-FIRST_WAIT_MINUTES)),
		},
		pluck="name",
		order_by="modified asc",
	)
	run_soon(CALL_JOB, names, QUEUE)


def person_status(sales_order: str, request_id: str) -> str:
	"""Where the order's request stands, with its calls locked, for a person who may change the order."""
	frappe.has_permission(SALES_ORDER, "write", doc=sales_order, throw=True)
	lock_calls(sales_order, request_id)
	status = request_status(sales_order, request_id)
	if not status:
		frappe.throw(
			_("Sales Order {0} has no partner request {1}.").format(sales_order, request_id),
			frappe.DoesNotExistError,
		)

	return status


def queue_call(service: str, sales_order: str, reference: str, status: str) -> None:
	"""Puts the request's call of `service` back in the queue with fresh tries, or makes one when it has none (never
	made, or cleared by Frappe), and asks for its job. The request stands at `status` meanwhile."""
	calls = frappe.get_all(
		INTEGRATION_REQUEST,
		filters={
			"integration_request_service": service,
			"request_id": reference,
			"reference_doctype": SALES_ORDER,
			"reference_docname": sales_order,
		},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if calls:
		call = calls[0]
		frappe.db.set_value(
			INTEGRATION_REQUEST,
			call,
			{"status": CALL_QUEUED, TRIES_FIELD: 0, "error": "", NEXT_TRY_FIELD: None},
		)
	else:
		lines = request_lines(sales_order, reference)
		call = new_call(service, reference, sales_order, lines[0].get(POINT_FIELD), lines)

	set_status(sales_order, reference, status)
	run_soon(CALL_JOB, [call], QUEUE)


@frappe.whitelist(methods=["POST"])
def send_again(sales_order: str, request_id: str) -> str:
	"""The order's Send again button: a request that failed or was refused goes out again, now, under the same
	reference, with fresh tries. For a cancelled one, the lines it still holds on its point go in a new request, with
	the quantities the order has now, as a cancelled request is never sent again. Returns the reference sent."""
	status = person_status(sales_order, request_id)
	if status not in (SEND_FAILED, REFUSED, CANCELLED):
		frappe.throw(_("A request that is {0} cannot be sent again.").format(_(status)))

	if not order_sends(sales_order):
		frappe.throw(
			_("Sales Order {0} is on hold, closed or not submitted: nothing is sent to the partner.").format(
				sales_order
			)
		)

	if status != CANCELLED:
		queue_call(SEND_SERVICE, sales_order, request_id, QUEUED)
		return request_id

	lines = [row for row in with_partner(request_lines(sales_order, request_id)) if is_reserved(row)]
	if not lines:
		frappe.throw(_("No line of {0} is left to send again.").format(request_id))

	reference, call = make_request(sales_order, lines[0].get(POINT_FIELD), lines)
	run_soon(CALL_JOB, [call], QUEUE)
	return reference


@frappe.whitelist(methods=["POST"])
def cancel_at_partner(sales_order: str, request_id: str) -> str:
	"""The order's Cancel at partner button. A request the partner never took is cancelled at once; one it may hold is
	asked of the partner, now, with fresh tries. Returns the new status."""
	status = person_status(sales_order, request_id)
	if status in NEVER_TAKEN:
		cancel_here(sales_order, request_id, _("Cancelled before the partner took it."))
		return CANCELLED

	if status not in MAY_HOLD:
		frappe.throw(_("A request that is {0} cannot be cancelled.").format(_(status)))

	call_off_sends(sales_order, request_id)
	queue_call(CANCEL_SERVICE, sales_order, request_id, CANCELLING)
	return CANCELLING


def retry(request) -> str:
	"""Retry on a failed partner call's Integration Request (`integration_request/retry.py`): a send goes again
	(`send_again`), a cancel is asked again (`cancel_at_partner`), under the same reference."""
	if request.integration_request_service == CANCEL_SERVICE:
		return cancel_at_partner(request.reference_docname, request.request_id)

	return send_again(request.reference_docname, request.request_id)


def cancel_here(sales_order: str, reference: str, note: str) -> None:
	"""Cancels a request the partner never took: its send call is called off, with no call to the partner."""
	set_status(sales_order, reference, CANCELLED)
	call_off_sends(sales_order, reference)
	frappe.get_doc(SALES_ORDER, sales_order).add_comment("Info", f"{reference}: {note}")


def call_off_sends(sales_order: str, reference: str) -> None:
	"""Calls off the request's send call that waits or failed, so it is not tried again and shows no Retry."""
	for call in frappe.get_all(
		INTEGRATION_REQUEST,
		filters={
			"integration_request_service": SEND_SERVICE,
			"request_id": reference,
			"reference_doctype": SALES_ORDER,
			"reference_docname": sales_order,
			"status": ("in", (CALL_QUEUED, CALL_FAILED)),
		},
		pluck="name",
	):
		frappe.db.set_value(INTEGRATION_REQUEST, call, {"status": CALL_OFF, NEXT_TRY_FIELD: None})


def check_order_cancel(doc, method=None) -> None:
	"""Sales Order `before_cancel`. The partner decides first: an order with a request the partner may hold is refused
	until the request is cancelled at the partner. A request the partner never took is cancelled with the order. The
	cancel saves the order's lines, so they get where each request stands now."""
	references = sorted({row.get(REQUEST_FIELD) for row in doc.get("items") or [] if row.get(REQUEST_FIELD)})
	statuses = {}
	for reference in references:
		lock_calls(doc.name, reference)
		status = request_status(doc.name, reference)
		if status in NEVER_TAKEN:
			cancel_here(doc.name, reference, _("Cancelled with the order."))
			status = CANCELLED

		statuses[reference] = status

	held = [f"{reference} ({_(status)})" for reference, status in statuses.items() if status != CANCELLED]
	if held:
		frappe.throw(
			_("The partner has this order: use Cancel at partner on {0} first.").format(", ".join(held)),
			title=_("With the partner"),
		)

	for row in doc.get("items") or []:
		if row.get(REQUEST_FIELD):
			row.set(PARTNER_STATUS_FIELD, statuses[row.get(REQUEST_FIELD)])


def check_held_lines(doc, method=None) -> None:
	"""Sales Order `validate` and `before_update_after_submit`. Only Hub Core sets a line's request and its status, so a
	save keeps what is stored, even from a form opened before the send. A line held by a request that is not cancelled
	cannot be removed, changed in quantity or unit, or moved to another point, as Shopify does not let a merchant edit
	what a fulfillment service holds. A line of a cancelled request that moves to another point leaves the request, so
	it goes to its new point's partner. Update Items changes and deletes a line before the order saves:
	`check_held_line_change`, `check_held_line_delete`."""
	before = doc.get_doc_before_save()
	stored = {row.name: row for row in (before.get("items") or [])} if before else {}
	now = {row.name: row for row in doc.get("items") or []}
	for name, row in now.items():
		old = stored.get(name)
		row.set(REQUEST_FIELD, old.get(REQUEST_FIELD) if old else None)
		row.set(PARTNER_STATUS_FIELD, old.get(PARTNER_STATUS_FIELD) if old else None)

	for old in stored.values():
		if not old.get(REQUEST_FIELD):
			continue

		new = now.get(old.name)
		if old.get(PARTNER_STATUS_FIELD) != CANCELLED:
			if new is None or held_changed(old, new):
				refuse_held(old, old.get(REQUEST_FIELD))
		elif new is not None and new.get(POINT_FIELD) != old.get(POINT_FIELD):
			new.set(REQUEST_FIELD, None)
			new.set(PARTNER_STATUS_FIELD, None)


def held_changed(row, new) -> bool:
	return (new.get(POINT_FIELD), new.uom, flt(new.qty), flt(new.conversion_factor)) != (
		row.get(POINT_FIELD),
		row.uom,
		flt(row.qty),
		flt(row.conversion_factor),
	)


def is_held(row) -> bool:
	"""True for a line held by a request that is not cancelled."""
	return bool(row.get(REQUEST_FIELD)) and row.get(PARTNER_STATUS_FIELD) != CANCELLED


def check_held_line_change(doc, method=None) -> None:
	"""Sales Order Item `before_update_after_submit`, which Update Items runs on each line it changes: a line held by a
	request that is not cancelled keeps its quantity and unit. Update Items saves the line before the order, so the
	order's `check_held_lines` finds the new quantity already saved; the rate may change."""
	before = doc.get_doc_before_save()
	if before and is_held(before) and held_changed(before, doc):
		refuse_held(doc, before.get(REQUEST_FIELD))


def check_held_line_delete(doc, method=None) -> None:
	"""Sales Order Item `on_trash`, which Update Items runs on each line it removes: a line held by a request that is
	not cancelled stays."""
	if is_held(doc):
		refuse_held(doc, doc.get(REQUEST_FIELD))


def refuse_held(row, reference: str) -> None:
	frappe.throw(
		_("Row {0} ({1}) is with the partner in {2}: use Cancel at partner first.").format(
			row.idx, row.item_code, reference
		),
		title=_("With the partner"),
	)
