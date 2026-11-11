# License: MIT
"""Sends a Partner point's work to its partner, and cancels it there, through the company hooks
`hub_erp_partner_send` and `hub_erp_partner_cancel` (docs/fulfillment-points.md).

The model is Shopify's fulfillment request and Medusa's fulfillment provider: Hub Core keeps one **Partner Request** per
request (some lines of one order on one Partner point) with where it stands, and the company's functions talk to the
partner. Hub Core ships no function and no partner integration; with no send function nothing is sent.

- **Send.** A line goes to the partner when its work is With partner (the order is submitted and paid, not on hold)
  and the line's own stock is all reserved: a stock line, not drop shipped, with something left to ship. With part
  shipments, a line still short waits, and goes in a later request of its own once it is reserved. The stage refresh
  (`orders.refresh_works`) asks for the order's merged job (`ask_to_send`); the job makes the request, links its lines
  to it (`fulfillment_partner_request`), saves that, then calls the send functions. So a save never waits for the
  partner, and a line with a request is not sent again by a re-save or a later refresh.
- **The functions.** `(request, sales_order, point)`, in install order. A function returns True when it took the
  request (the point's partner is its own), or None to leave it to the next one, as Medusa has one provider per
  option. It raises `PartnerRefused` when the partner said no; any other exception is a failure. Its own writes are
  undone when it raises. The request's name stays the same across tries: an integration gives it to the partner as
  the order's reference, so a request sent twice (an answer lost on the way back) is still one order there.
- **Retry.** A failed try goes to the Error Log, on the order, and the request is tried again by `retry_due` (every 10
  minutes) after 10, 20, 40, 80 and 160 minutes: 6 tries in all, as Saleor's webhooks and OCA's queue_job stop after
  5 retries. Then a person uses **Send again**, which also re-sends a Refused request. No send is tried while the
  order is On Hold, Closed or not submitted; the request waits, with its tries kept, and goes when the order is back.
  Send again on a Cancelled request makes a new request of the point's lines it held, as the order has them now.
- **Cancel: the partner decides first** (captain's call, as Shopify and Medusa). An order with a request the partner
  may hold cannot be cancelled in ERPNext (`check_order_cancel`), and its held lines cannot be removed, changed in
  quantity or unit, or moved to another point (`check_held_lines`). A person uses **Cancel at partner**: the cancel functions
  ask the partner, with the same retry. When the partner confirms, the request is Cancelled and the order can be
  cancelled. When it refuses (it has shipped), the request is Cancel refused and the order stays: the integration's
  Delivery Note comes as usual. A request the partner never took (Queued, Refused) is cancelled here at once, and an
  order cancel does that by itself. **Partner confirmed cancel** records the partner's yes that came outside Hub Core
  (by phone or email, or for a company with no cancel function); never after a refusal.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_link_to_form, now_datetime

from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.merged_jobs import run_soon
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, POINT_FIELD
from hub_erp.shipping.orders import (
	LINE_STAGE_FIELD,
	REQUEST_FIELD,
	SALES_ORDER,
	SALES_ORDER_ITEM,
	is_stock_item,
	order_lines,
	works_of,
)
from hub_erp.shipping.stage import TOLERANCE, WITH_PARTNER
from hub_erp.shipping.types.partner_refused import PartnerRefused

PARTNER_REQUEST = "Partner Request"
SEND_HOOK = "hub_erp_partner_send"
CANCEL_HOOK = "hub_erp_partner_cancel"
ORDER_JOB = "hub_erp.shipping.partner_send.send_order"
REQUEST_JOB = "hub_erp.shipping.partner_send.run_request"
QUEUE = "long"
SAVEPOINT = "hub_erp_partner_send"
MANAGERS = ("System Manager", "Stock Manager")
# ERPNext's Sales Order statuses in which nothing is sent to the partner.
NOT_SENDING = ("On Hold", "Closed")

QUEUED = "Queued"
SENT = "Sent"
SEND_FAILED = "Send failed"
REFUSED = "Refused"
CANCELLING = "Cancelling"
CANCELLED = "Cancelled"
CANCEL_FAILED = "Cancel failed"
CANCEL_REFUSED = "Cancel refused"
# The partner may hold these: a failed send may have reached it before its answer was lost. A cancel asks the partner.
MAY_HOLD = (SENT, SEND_FAILED, CANCEL_FAILED, CANCEL_REFUSED)
# The partner never took these: a cancel needs no call.
NEVER_TAKEN = (QUEUED, REFUSED)
# A person may record the partner's yes to a cancel from these; after a refusal the goods come back as a return.
MAY_CONFIRM_CANCEL = (SENT, SEND_FAILED, CANCELLING, CANCEL_FAILED)
# Tries in all, the first included; the wait after the first failure, doubled after each later one.
TRIES = 6
FIRST_WAIT_MINUTES = 10

STATE_FIELDS = ["name", "status", "tries", "sales_order", "fulfillment_point", "partner"]


def ask_to_send(name: str, works: dict[str, list], stages: dict[str, str]) -> None:
	"""From `orders.refresh_works`: asks for the order's send job when a work is With partner and has a line to send,
	and the company has a send function."""
	partner_works = {point: lines for point, lines in works.items() if stages.get(point) == WITH_PARTNER}
	if not partner_works or not hook_functions(SEND_HOOK):
		return

	states = request_states([row for lines in partner_works.values() for row in lines])
	if any(lines_to_send(point, lines, states) for point, lines in partner_works.items()):
		run_soon(ORDER_JOB, [name], QUEUE)


def send_order(name: str, notes: list[str]) -> None:
	"""The merged job's work for one Sales Order: one new request for the lines to send of each work in With partner,
	saved with its lines linked, then sent."""
	if not hook_functions(SEND_HOOK) or not order_sends(name):
		return

	rows = order_lines(name)
	states = request_states(rows)
	for point, lines in works_of(rows).items():
		to_send = lines_to_send(point, with_partner(lines), states)
		if to_send:
			run_request(make_request(name, point, to_send), [])


def order_sends(name: str) -> bool:
	"""True while the order is submitted and not On Hold or Closed: only then does a request go to the partner."""
	order = frappe.db.get_value(SALES_ORDER, name, ["docstatus", "status"], as_dict=True)
	return bool(order) and order.docstatus == 1 and order.status not in NOT_SENDING


def with_partner(lines: list) -> list:
	# The stage is the work's, so every line of the work has it.
	return [row for row in lines if row.get(LINE_STAGE_FIELD) == WITH_PARTNER]


def lines_to_send(point: str, lines: list, states: dict) -> list:
	"""The lines of the point's work that go in a new request: reserved (`is_reserved`), and held by no request: none,
	or a cancelled one of another point (the line moved). A line whose request was cancelled on this point waits for
	Send again on that request (`send_again`)."""
	return [row for row in lines if is_reserved(row) and is_free(row, point, states)]


def is_reserved(row) -> bool:
	"""True for a stock line the partner ships (not drop shipped by a supplier) with something left to ship, all of it
	reserved."""
	if row.get("delivered_by_supplier") or not is_stock_item(row.item_code):
		return False

	pending = flt(row.stock_qty) - flt(row.delivered_qty) * (flt(row.conversion_factor) or 1)
	return pending > TOLERANCE and flt(row.stock_reserved_qty) >= pending - TOLERANCE


def is_free(row, point: str, states: dict) -> bool:
	request = row.get(REQUEST_FIELD)
	if not request:
		return True

	state = states.get(request)
	return state is None or (state.status == CANCELLED and state.fulfillment_point != point)


def request_states(rows) -> dict:
	"""The status and point of the requests the lines `rows` are linked to, by request name."""
	names = sorted({row.get(REQUEST_FIELD) for row in rows if row.get(REQUEST_FIELD)})
	if not names:
		return {}

	states = frappe.get_all(
		PARTNER_REQUEST, filters={"name": ("in", names)}, fields=["name", "status", "fulfillment_point"]
	)
	return {state.name: state for state in states}


def make_request(name: str, point: str, lines: list) -> str:
	"""A new Queued request for the lines, which are linked to it. Saved before anything is sent, so a send that dies
	leaves the request to try again, not lines with none."""
	request = frappe.get_doc(
		{
			"doctype": PARTNER_REQUEST,
			"sales_order": name,
			"fulfillment_point": point,
			"partner": frappe.db.get_value(FULFILLMENT_POINT, point, "partner"),
			"status": QUEUED,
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
	).insert(ignore_permissions=True)

	for row in lines:
		frappe.db.set_value(SALES_ORDER_ITEM, row.name, REQUEST_FIELD, request.name, update_modified=False)

	frappe.db.commit()
	return request.name


def run_request(name: str, notes: list[str]) -> None:
	"""Sends the request, or cancels it at the partner, as its status asks; anything else is left. The merged job's
	work for one request, and what `retry_due` asks for. The request is locked while its functions run, so two jobs
	never send it at once. A send waits, with no try counted, while the order does not send (`order_sends`)."""
	state = frappe.db.get_value(PARTNER_REQUEST, name, STATE_FIELDS, as_dict=True, for_update=True)
	if not state:
		return

	if state.status in (QUEUED, SEND_FAILED):
		if not order_sends(state.sales_order):
			return

		outcomes = (SEND_HOOK, SENT, REFUSED, SEND_FAILED)
	elif state.status in (CANCELLING, CANCEL_FAILED):
		outcomes = (CANCEL_HOOK, CANCELLED, CANCEL_REFUSED, CANCEL_FAILED)
	else:
		return

	hook, done, refused, failure = outcomes
	order = frappe.get_doc(SALES_ORDER, state.sales_order)
	tries = cint(state.tries) + 1
	try:
		took = call_functions(
			hook_functions(hook),
			frappe.get_doc(PARTNER_REQUEST, name),
			order,
			frappe.get_doc(FULFILLMENT_POINT, state.fulfillment_point),
		)
	except PartnerRefused as refusal:
		store(name, refused, tries, error=str(refusal))
		order.add_comment("Info", _("{0}: the partner said no: {1}").format(name, refusal))
	except Exception as error:  # noqa: BLE001 - any failure of an integration is tried again; the Error Log gets it
		fail(name, state, failure, tries, str(error) or type(error).__name__, frappe.get_traceback())
	else:
		if took:
			store(name, done, tries)
		else:
			reason = _("No {0} function took partner {1}.").format(
				hook, state.partner or state.fulfillment_point
			)
			fail(name, state, failure, tries, reason, reason)

	frappe.db.commit()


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


def fail(name: str, state, status: str, tries: int, error: str, details: str) -> None:
	"""A failed try: the Error Log gets it, on the order, and the request waits for its next try, or for a person
	after the last one."""
	wait = FIRST_WAIT_MINUTES * 2 ** (tries - 1)
	next_try = add_to_date(now_datetime(), minutes=wait) if tries < TRIES else None
	store(name, status, tries, error=error, next_try_at=next_try)
	frappe.log_error(
		title=f"Partner Request {name} for {state.sales_order}: {status}",
		message=details,
		reference_doctype=SALES_ORDER,
		reference_name=state.sales_order,
	)


def store(name: str, status: str, tries: int = 0, error: str = "", next_try_at=None) -> None:
	frappe.db.set_value(
		PARTNER_REQUEST,
		name,
		{"status": status, "tries": tries, "last_error": error, "next_try_at": next_try_at},
	)


def retry_due() -> None:
	"""Every 10 minutes (`scheduler_events`): the failed sends and cancels whose next try is due, and the requests left
	Queued or Cancelling for 10 minutes, whose job was lost (a worker that died, a Redis that lost its list)."""
	now = now_datetime()
	names = frappe.get_all(
		PARTNER_REQUEST,
		filters={"status": ("in", (SEND_FAILED, CANCEL_FAILED)), "next_try_at": ("<=", now)},
		pluck="name",
		order_by="next_try_at asc",
	)
	names += frappe.get_all(
		PARTNER_REQUEST,
		filters={
			"status": ("in", (QUEUED, CANCELLING)),
			"modified": ("<", add_to_date(now, minutes=-FIRST_WAIT_MINUTES)),
		},
		pluck="name",
		order_by="modified asc",
	)
	run_soon(REQUEST_JOB, names, QUEUE)


def locked(name: str):
	"""The request's state, locked, for a person who may change its order."""
	sales_order = frappe.db.get_value(PARTNER_REQUEST, name, "sales_order")
	if not sales_order:
		frappe.throw(_("Partner Request {0} does not exist.").format(name), frappe.DoesNotExistError)

	frappe.has_permission(SALES_ORDER, "write", doc=sales_order, throw=True)
	return frappe.db.get_value(PARTNER_REQUEST, name, STATE_FIELDS, as_dict=True, for_update=True)


@frappe.whitelist(methods=["POST"])
def send_again(name: str) -> str:
	"""The Send again button: a request that failed or was refused goes out again, now, with fresh tries. For a
	cancelled one, the lines it still holds on its point go in a new request, with the quantities the order has now, as
	a cancelled request is never sent again. Returns the name of the request sent."""
	state = locked(name)
	if state.status not in (SEND_FAILED, REFUSED, CANCELLED):
		frappe.throw(_("A request that is {0} cannot be sent again.").format(_(state.status)))

	if not order_sends(state.sales_order):
		frappe.throw(
			_("Sales Order {0} is on hold, closed or not submitted: nothing is sent to the partner.").format(
				state.sales_order
			)
		)

	if state.status != CANCELLED:
		store(name, QUEUED)
		run_soon(REQUEST_JOB, [name], QUEUE)
		return name

	lines = [
		row
		for row in with_partner(works_of(order_lines(state.sales_order)).get(state.fulfillment_point, []))
		if row.get(REQUEST_FIELD) == name and is_reserved(row)
	]
	if not lines:
		frappe.throw(_("No line of {0} is left to send again.").format(name))

	new = make_request(state.sales_order, state.fulfillment_point, lines)
	run_soon(REQUEST_JOB, [new], QUEUE)
	return new


@frappe.whitelist(methods=["POST"])
def cancel_at_partner(name: str) -> str:
	"""The Cancel at partner button. A request the partner never took is cancelled at once; one it may hold is asked of
	the partner, now, with fresh tries. Returns the new status."""
	state = locked(name)
	if state.status in NEVER_TAKEN:
		cancel_here(state, _("Cancelled before the partner took it."))
		return CANCELLED

	if state.status not in MAY_HOLD:
		frappe.throw(_("A request that is {0} cannot be cancelled.").format(_(state.status)))

	store(name, CANCELLING)
	run_soon(REQUEST_JOB, [name], QUEUE)
	return CANCELLING


@frappe.whitelist(methods=["POST"])
def partner_confirmed_cancel(name: str) -> str:
	"""The Partner confirmed cancel button, for a System Manager or Stock Manager: the partner said yes to a cancel
	outside Hub Core (by phone or email, or for a company with no cancel function), so Hub Core records it without a
	call. Never after the partner refused: then the order stays and the goods come back as a return."""
	frappe.only_for(MANAGERS)
	state = locked(name)
	if state.status not in MAY_CONFIRM_CANCEL:
		frappe.throw(
			_("A request that is {0} cannot be recorded as cancelled by the partner.").format(_(state.status))
		)

	cancel_here(state, _("The partner confirmed the cancel, recorded by {0}.").format(frappe.session.user))
	return CANCELLED


def cancel_here(state, note: str) -> None:
	store(state.name, CANCELLED)
	frappe.get_doc(SALES_ORDER, state.sales_order).add_comment("Info", f"{state.name}: {note}")


def check_order_cancel(doc, method=None) -> None:
	"""Sales Order `before_cancel`. The partner decides first: an order with a request the partner may hold is refused
	until the request is cancelled at the partner. A request the partner never took is cancelled with the order."""
	held = []
	for name in frappe.get_all(
		PARTNER_REQUEST, filters={"sales_order": doc.name, "status": ("!=", CANCELLED)}, pluck="name"
	):
		state = frappe.db.get_value(PARTNER_REQUEST, name, STATE_FIELDS, as_dict=True, for_update=True)
		if state.status in NEVER_TAKEN:
			cancel_here(state, _("Cancelled with the order."))
		elif state.status != CANCELLED:
			held.append(state)

	if held:
		requests = ", ".join(
			f"{get_link_to_form(PARTNER_REQUEST, state.name)} ({_(state.status)})" for state in held
		)
		frappe.throw(
			_("The partner has this order: use Cancel at partner on {0} first.").format(requests),
			title=_("With the partner"),
		)


def check_held_lines(doc, method=None) -> None:
	"""Sales Order `validate` and `before_update_after_submit`: a line held by a request that is not cancelled cannot be
	removed, changed in quantity or unit, or moved to another point, as Shopify does not let a merchant edit what a
	fulfillment service holds. Update Items deletes a removed line before the order saves: `check_held_line_delete`."""
	before = doc.get_doc_before_save()
	held = [row for row in (before.get("items") or []) if row.get(REQUEST_FIELD)] if before else []
	if not held:
		return

	states = request_states(held)
	now = {row.name: row for row in doc.get("items") or []}
	for row in held:
		state = states.get(row.get(REQUEST_FIELD))
		if not state or state.status == CANCELLED:
			continue

		new = now.get(row.name)
		if new is None or held_changed(row, new):
			refuse_held(row, state.name)


def held_changed(row, new) -> bool:
	return (new.get(POINT_FIELD), new.uom, flt(new.qty), flt(new.conversion_factor)) != (
		row.get(POINT_FIELD),
		row.uom,
		flt(row.qty),
		flt(row.conversion_factor),
	)


def check_held_line_delete(doc, method=None) -> None:
	"""Sales Order Item `on_trash`, which Update Items runs on each line it removes: a line held by a request that is
	not cancelled stays."""
	request = doc.get(REQUEST_FIELD)
	status = frappe.db.get_value(PARTNER_REQUEST, request, "status") if request else None
	if status and status != CANCELLED:
		refuse_held(doc, request)


def refuse_held(row, request: str) -> None:
	frappe.throw(
		_("Row {0} ({1}) is with the partner in {2}: use Cancel at partner first.").format(
			row.idx, row.item_code, get_link_to_form(PARTNER_REQUEST, request)
		),
		title=_("With the partner"),
	)
