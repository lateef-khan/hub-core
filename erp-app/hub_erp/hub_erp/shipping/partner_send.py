# License: MIT
"""Sends a Partner point's work to its partner, and cancels it there, through the company hooks
`hub_erp_partner_send` and `hub_erp_partner_cancel` (docs/fulfillment-points.md).

A **partner send** is some lines of one order on one Partner point, sent to the point's partner (a 3PL). It is a draft
**Delivery Note**: ERPNext's own shipping document, the same draft a Ship or Pickup point's pick sheet is
(`actions.pick_sheet`), as Odoo keeps a Delivery Order and NetSuite an Item Fulfillment per shipment. Each line links to
its Sales Order line with ERPNext's own `so_detail`. The note's name is the reference the partner gets. When the partner
ships, the integration submits that same note, so the stock leaves then. Frappe never clears it. Hub Core ships no
function and no partner integration; with no send function nothing is sent.

- **Where it stands.** On the note: `fulfillment_point` (the Partner point) and `partner_status` (Queued, Sent, Send
  failed, Refused, Cancelling, Cancel failed, Cancel refused). A cancelled send is the discarded note (Frappe's discard:
  the note stays, as Cancelled); a shipped one is the submitted note. Each call to the partner, a send or a cancel, is a
  Frappe **Integration Request**: service "Partner send" or "Partner cancel", the reference as its Request ID, the note
  as its reference document, the point, partner and lines in its data, and its status (Queued, Completed, Failed,
  Cancelled), tries and error. Frappe clears an Integration Request after the days a company sets in Log Settings;
  nothing here needs an old one, and a call whose log is gone gets a new one under the same reference.
- **Send.** A line goes to the partner when its work is With partner (the order is submitted and paid, not on hold)
  and the line's own stock is all reserved: a stock line, not drop shipped, with something left to ship. With part
  shipments, a line still short waits, and goes in a later note of its own once it is reserved. The stage refresh
  (`orders.refresh_works`) asks for the order's merged job (`ask_to_send`); the job makes the note, makes the send call,
  saves both, then calls the send functions. So a save never waits for the partner. A line on a draft partner note is
  not sent again, and a line whose last partner note on its point was discarded waits for Send again.
- **The functions.** `(request, note, point)`, in install order, where `request` is the Integration Request of the call
  and `note` the Delivery Note. A function returns True when it took the call (the point's partner is its own), or None
  to leave it to the next one, as Medusa has one provider per option. It raises `PartnerRefused` when the partner said
  no; any other exception is a failure. Its own writes are undone when it raises. The reference stays the same across
  tries and on the cancel, so a send tried twice (an answer lost on the way back) is still one order there.
- **Retry.** A failed try goes to the Error Log, on the note, and the call is tried again by `retry_due` (every 10
  minutes) after 10, 20, 40, 80 and 160 minutes: 6 tries in all, as Saleor's webhooks and OCA's queue_job stop after
  5 retries. Then a person uses **Send again** on the note, or **Retry** on the Integration Request, which also re-send
  a Refused note. No send is tried while the order is On Hold, Closed or not submitted; the call waits, with its tries
  kept, and goes when the order is back. Send again on a discarded note makes a new note of the lines it held that are
  still on its point, as the order has them now.
- **Ship.** The integration fills the note's transporter and tracking number (`lr_no`) and submits it. It may lower a
  line or leave one out when the partner shipped less; the rest then becomes a new draft note under the same reference
  (`make_backorder`, Odoo's backorder), still Sent.
- **Cancel: the partner decides first** (captain's call, as Shopify and Medusa). An order with a note the partner may
  hold cannot be cancelled in ERPNext (`check_order_cancel`), its held lines cannot be removed, changed in quantity or
  unit, or moved to another point (`check_held_lines`), and the note's own lines cannot change, nor can it be deleted
  or discarded (`check_partner_note`, `check_note_delete`, `check_note_discard`). A person uses **Cancel at partner** on
  the note: the cancel functions ask the partner, with the same retry. When the partner confirms, the note is
  discarded and the order can be cancelled. When it refuses (it has shipped), the note is Cancel refused and stays: the
  integration submits it as usual. A note the partner never took (Queued, Refused) is discarded here at once, and an
  order cancel does that by itself. Only the partner's answer, through a cancel function, discards a note it holds: a
  company that plugs in a send function plugs in a cancel function too, as a Medusa provider implements
  `cancelFulfillment`.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, now_datetime

from hub_erp.integration_request.custom_fields import NEXT_TRY_FIELD, TRIES_FIELD
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.merged_jobs import run_soon
from hub_erp.shipping.actions import pick_sheet
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, POINT_FIELD
from hub_erp.shipping.orders import (
	DELIVERY_NOTE,
	DELIVERY_NOTE_ITEM,
	LINE_STAGE_FIELD,
	SALES_ORDER,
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
# ERPNext's Sales Order statuses in which nothing is sent to the partner.
NOT_SENDING = ("On Hold", "Closed")

# The Delivery Note fields of a partner send: its Partner point (set only on a partner send), where it stands, and for
# the rest of a part ship, the note whose reference it keeps.
NOTE_POINT_FIELD = POINT_FIELD
PARTNER_STATUS_FIELD = "partner_status"
BACKORDER_FIELD = "partner_backorder_of"
NOTE_FIELDS = (NOTE_POINT_FIELD, PARTNER_STATUS_FIELD, BACKORDER_FIELD)
# Set on a note Hub Core discards because the partner confirmed the cancel, or never took it.
DISCARD_FLAG = "hub_erp_partner_discard"

# Where a partner send stands, on its note. Cancelled is the discarded note, not a status it keeps.
QUEUED = "Queued"
SENT = "Sent"
SEND_FAILED = "Send failed"
REFUSED = "Refused"
CANCELLING = "Cancelling"
CANCELLED = "Cancelled"
CANCEL_FAILED = "Cancel failed"
CANCEL_REFUSED = "Cancel refused"
STATUSES = (QUEUED, SENT, SEND_FAILED, REFUSED, CANCELLING, CANCEL_FAILED, CANCEL_REFUSED)
# The partner may hold these: a failed send may have reached it before its answer was lost. A cancel asks the partner.
MAY_HOLD = (SENT, SEND_FAILED, CANCEL_FAILED, CANCEL_REFUSED)
# The partner never took these: a cancel needs no call.
NEVER_TAKEN = (QUEUED, REFUSED)

# Integration Request's own statuses for a call: it waits, went through, failed, or was called off.
CALL_QUEUED = "Queued"
CALL_DONE = "Completed"
CALL_FAILED = "Failed"
CALL_OFF = "Cancelled"

# Each kind of call: its hook, and where the note stands while it waits, when the partner took it, when the partner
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


def reference_of(note) -> str:
	"""The reference the partner has: the note's name, or for the rest of a part ship, the first note's."""
	return note.get(BACKORDER_FIELD) or note.name


def order_of(note) -> str:
	return note.get("items")[0].against_sales_order


def ask_to_send(name: str, works: dict[str, list], stages: dict[str, str]) -> None:
	"""From `orders.refresh_works`: asks for the order's send job when a work is With partner and has a line to send,
	and the company has a send function."""
	partner_works = [lines for point, lines in works.items() if stages.get(point) == WITH_PARTNER]
	if not partner_works or not hook_functions(SEND_HOOK):
		return

	notes = partner_notes(name)
	if any(lines_to_send(lines, notes) for lines in partner_works):
		run_soon(ORDER_JOB, [name], QUEUE)


def send_order(name: str, _notes: list[str]) -> None:
	"""The merged job's work for one Sales Order: one new partner note for the lines to send of each work in With
	partner, saved with its send call, then sent."""
	if not hook_functions(SEND_HOOK) or not order_sends(name):
		return

	notes = partner_notes(name)
	for point, lines in works_of(order_lines(name)).items():
		to_send = lines_to_send(with_partner(lines), notes)
		if not to_send:
			continue

		sent = make_send(name, point, to_send)
		if sent:
			run_call(sent[1], [])


def order_sends(name: str) -> bool:
	"""True while the order is submitted and not On Hold or Closed: only then does a note go to the partner."""
	order = frappe.db.get_value(SALES_ORDER, name, ["docstatus", "status"], as_dict=True)
	return bool(order) and order.docstatus == 1 and order.status not in NOT_SENDING


def with_partner(lines: list) -> list:
	# The stage is the work's, so every line of the work has it.
	return [row for row in lines if row.get(LINE_STAGE_FIELD) == WITH_PARTNER]


def partner_notes(name: str) -> list:
	"""The order's partner notes, oldest first, each with `so_details`: the order lines it holds."""
	rows = frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_sales_order": name, "parenttype": DELIVERY_NOTE},
		fields=["parent", "so_detail"],
	)
	held: dict[str, set] = {}
	for row in rows:
		held.setdefault(row.parent, set()).add(row.so_detail)

	if not held:
		return []

	notes = frappe.get_all(
		DELIVERY_NOTE,
		filters={"name": ("in", sorted(held)), NOTE_POINT_FIELD: ("is", "set")},
		fields=["name", "docstatus", NOTE_POINT_FIELD],
		order_by="creation asc",
	)
	for note in notes:
		note["so_details"] = held[note.name]

	return notes


def lines_to_send(lines: list, notes: list) -> list:
	"""The lines that go in a new note: reserved (`is_reserved`), and whose last partner note on their point is
	neither a draft (the partner has it) nor discarded (it waits for Send again). A line moved to another point has no
	note there yet."""
	return [row for row in lines if is_reserved(row) and not waits(row, notes)]


def waits(row, notes: list) -> bool:
	mine = [
		note
		for note in notes
		if row.name in note.so_details and note.get(NOTE_POINT_FIELD) == row.get(POINT_FIELD)
	]
	return bool(mine) and mine[-1].docstatus != 1


def is_reserved(row) -> bool:
	"""True for a stock line the partner ships (not drop shipped by a supplier) with something left to ship, all of it
	reserved."""
	if row.get("delivered_by_supplier") or not is_stock_item(row.item_code):
		return False

	pending = flt(row.stock_qty) - flt(row.delivered_qty) * (flt(row.conversion_factor) or 1)
	return pending > TOLERANCE and flt(row.stock_reserved_qty) >= pending - TOLERANCE


def make_send(name: str, point: str, lines: list) -> tuple[str, str] | None:
	"""A new Queued partner note of the lines' reserved stock (`actions.pick_sheet`), and its send call. Saved before
	anything is sent, so a send that dies leaves the call to try again. Returns the note and its call, or None when
	ERPNext maps no line."""
	note = pick_sheet(name, point, {row.name for row in lines})
	if not note.get("items"):
		return None

	note.set(NOTE_POINT_FIELD, point)
	note.set(PARTNER_STATUS_FIELD, QUEUED)
	note.insert(ignore_permissions=True)
	call = new_call(SEND_SERVICE, note)
	frappe.db.commit()
	return note.name, call


def new_call(service: str, note) -> str:
	"""A Queued Integration Request for a call of `service` on the note, with its lines in its data."""
	point = note.get(NOTE_POINT_FIELD)
	partner = frappe.db.get_value(FULFILLMENT_POINT, point, "partner")
	data = {
		"fulfillment_point": point,
		"partner": partner,
		"sales_order": order_of(note),
		"lines": [
			{
				"sales_order_item": row.so_detail,
				"item_code": row.item_code,
				"qty": flt(row.qty),
				"uom": row.uom,
				"warehouse": row.warehouse,
			}
			for row in note.get("items")
		],
	}
	return (
		frappe.get_doc(
			{
				"doctype": INTEGRATION_REQUEST,
				"integration_request_service": service,
				"request_id": reference_of(note),
				"request_description": f"{point} ({partner})" if partner else point,
				"reference_doctype": DELIVERY_NOTE,
				"reference_docname": note.name,
				"status": CALL_QUEUED,
				"data": json.dumps(data, indent=1),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def note_values(name: str):
	return frappe.db.get_value(DELIVERY_NOTE, name, ["name", "docstatus", *NOTE_FIELDS], as_dict=True)


def lock_calls(note) -> None:
	"""Locks the note's calls, so a person waits for a job making one of them. The lock is on the calls, not on the
	note, so the note is not held while the partner answers. Integration Request's index on `request_id`
	(`integration_request/custom_fields.py`) keeps it to this reference's calls, not the whole table."""
	frappe.db.get_values(
		INTEGRATION_REQUEST,
		{
			"request_id": reference_of(note),
			"reference_doctype": DELIVERY_NOTE,
			"reference_docname": note.name,
		},
		"name",
		for_update=True,
	)


def set_status(note: str, status: str | None) -> None:
	frappe.db.set_value(DELIVERY_NOTE, note, PARTNER_STATUS_FIELD, status, update_modified=False)


def run_call(name: str, _notes: list[str]) -> None:
	"""Makes the call (a send or a cancel) when it waits, or failed and its next try is due; anything else is left. The
	merged job's work for one Integration Request, and what `retry_due` asks for. A send waits, with no try counted,
	while the order does not send (`order_sends`). A note that is no longer a draft (shipped or discarded) has nothing
	left to call: its call is called off."""
	call = frappe.db.get_value(INTEGRATION_REQUEST, name, CALL_FIELDS, as_dict=True, for_update=True)
	if not call or call.integration_request_service not in SERVICES:
		return

	hook, waiting, _done, _refused, failure = SERVICES[call.integration_request_service]
	note = note_values(call.reference_docname)
	due = call.status == CALL_QUEUED or (call.status == CALL_FAILED and call.get(NEXT_TRY_FIELD))
	if not note or note.docstatus != 0:
		if due:
			frappe.db.set_value(INTEGRATION_REQUEST, call.name, {"status": CALL_OFF, NEXT_TRY_FIELD: None})
			frappe.db.commit()

		return

	if note.get(PARTNER_STATUS_FIELD) not in (waiting, failure) or not due:
		return

	doc = frappe.get_doc(DELIVERY_NOTE, note.name)
	if hook == SEND_HOOK and not order_sends(order_of(doc)):
		return

	point = frappe.get_doc(FULFILLMENT_POINT, note.get(NOTE_POINT_FIELD))
	try_call(call, doc, point)
	frappe.db.commit()


def try_call(call, note, point) -> None:
	"""One try of the call: the partner functions run, and the call and its note get what came of it."""
	hook, _waiting, done, refused, failure = SERVICES[call.integration_request_service]
	tries = cint(call.get(TRIES_FIELD)) + 1

	try:
		took = call_functions(
			hook_functions(hook), frappe.get_doc(INTEGRATION_REQUEST, call.name), note, point
		)
	except PartnerRefused as refusal:
		store(call, note, refused, CALL_FAILED, tries, error=str(refusal))
		note.add_comment("Info", _("The partner said no: {0}").format(refusal))
	except Exception as error:  # noqa: BLE001 - any failure of an integration is tried again; the Error Log gets it
		fail(call, note, failure, tries, str(error) or type(error).__name__, frappe.get_traceback())
	else:
		if took:
			store(call, note, done, CALL_DONE, tries)
		else:
			reason = _("No {0} function took partner {1}.").format(hook, point.partner or point.name)
			fail(call, note, failure, tries, reason, reason)


def call_functions(functions, request, note, point) -> bool:
	"""True when a function took the call. A function that raises has its own writes undone."""
	for function in functions:
		frappe.db.savepoint(SAVEPOINT)
		try:
			if function(request, note, point):
				return True
		except Exception:
			frappe.db.rollback(save_point=SAVEPOINT)
			raise

	return False


def fail(call, note, status: str, tries: int, error: str, details: str) -> None:
	"""A failed try: the Error Log gets it, on the note, and the call waits for its next try, or for a person after
	the last one."""
	wait = FIRST_WAIT_MINUTES * 2 ** (tries - 1)
	next_try = add_to_date(now_datetime(), minutes=wait) if tries < TRIES else None
	store(call, note, status, CALL_FAILED, tries, error=error, next_try_at=next_try)
	frappe.log_error(
		title=f"{call.integration_request_service} {call.request_id} for {note.name}: {status}",
		message=details,
		reference_doctype=DELIVERY_NOTE,
		reference_name=note.name,
	)


def store(call, note, status: str, call_status: str, tries: int, error: str = "", next_try_at=None) -> None:
	"""The call's outcome on its Integration Request, and where the note stands: a confirmed cancel discards it."""
	frappe.db.set_value(
		INTEGRATION_REQUEST,
		call.name,
		{"status": call_status, TRIES_FIELD: tries, "error": error, NEXT_TRY_FIELD: next_try_at},
	)
	if status == CANCELLED:
		discard(note)
	else:
		set_status(note.name, status)


def discard(note) -> None:
	"""Frappe's own discard of the draft note: it stays, as Cancelled, and the order no longer counts it."""
	note.flags.ignore_permissions = True
	note.flags[DISCARD_FLAG] = True
	note.discard()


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


def person_note(delivery_note: str):
	"""The partner note, with its calls locked, for a person who may change it."""
	frappe.has_permission(DELIVERY_NOTE, "write", doc=delivery_note, throw=True)
	note = note_values(delivery_note)
	if not note or not note.get(NOTE_POINT_FIELD):
		frappe.throw(
			_("Delivery Note {0} is not a partner send.").format(delivery_note), frappe.DoesNotExistError
		)

	lock_calls(note)
	return note_values(delivery_note)


def queue_call(service: str, note, status: str) -> None:
	"""Puts the note's call of `service` back in the queue with fresh tries, or makes one when it has none (cleared by
	Frappe), and asks for its job. The note stands at `status` meanwhile."""
	calls = frappe.get_all(
		INTEGRATION_REQUEST,
		filters={
			"integration_request_service": service,
			"request_id": reference_of(note),
			"reference_doctype": DELIVERY_NOTE,
			"reference_docname": note.name,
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
		call = new_call(service, frappe.get_doc(DELIVERY_NOTE, note.name))

	set_status(note.name, status)
	run_soon(CALL_JOB, [call], QUEUE)


@frappe.whitelist(methods=["POST"])
def send_again(delivery_note: str) -> str:
	"""The note's Send again button: a note whose send failed or was refused goes out again, now, under the same
	reference, with fresh tries. For a discarded note, the lines it held that are still on its point and on no other
	draft partner note go in a new note, with the quantities the order has now. Returns the note sent."""
	note = person_note(delivery_note)
	status = note.get(PARTNER_STATUS_FIELD)
	if note.docstatus == 1 or (note.docstatus == 0 and status not in (SEND_FAILED, REFUSED)):
		frappe.throw(_("A partner send that is {0} cannot be sent again.").format(_(status or SENT)))

	doc = frappe.get_doc(DELIVERY_NOTE, note.name)
	order = order_of(doc)
	if not order_sends(order):
		frappe.throw(
			_("Sales Order {0} is on hold, closed or not submitted: nothing is sent to the partner.").format(
				order
			)
		)

	if note.docstatus == 0:
		queue_call(SEND_SERVICE, note, QUEUED)
		return note.name

	point = note.get(NOTE_POINT_FIELD)
	had = {row.so_detail for row in doc.get("items")}
	lines = [
		row
		for row in with_partner(order_lines(order))
		if row.name in had and row.get(POINT_FIELD) == point and is_reserved(row)
	]
	held = held_lines(row.name for row in lines)
	lines = [row for row in lines if row.name not in held]
	sent = make_send(order, point, lines) if lines else None
	if not sent:
		frappe.throw(_("No line of {0} is left to send again.").format(note.name))

	new, call = sent
	run_soon(CALL_JOB, [call], QUEUE)
	return new


@frappe.whitelist(methods=["POST"])
def cancel_at_partner(delivery_note: str) -> str:
	"""The note's Cancel at partner button. A note the partner never took is discarded at once; one it may hold is
	asked of the partner, now, with fresh tries. Returns the new status."""
	note = person_note(delivery_note)
	status = note.get(PARTNER_STATUS_FIELD)
	if note.docstatus == 0 and status in NEVER_TAKEN:
		cancel_here(note.name, _("Cancelled before the partner took it."))
		return CANCELLED

	if note.docstatus != 0 or status not in MAY_HOLD:
		frappe.throw(_("A partner send that is {0} cannot be cancelled.").format(_(status or CANCELLED)))

	call_off_sends(note.name)
	queue_call(CANCEL_SERVICE, note, CANCELLING)
	return CANCELLING


def retry(request) -> str:
	"""Retry on a failed partner call's Integration Request (`integration_request/retry.py`): a send goes again
	(`send_again`), a cancel is asked again (`cancel_at_partner`), under the same reference."""
	if request.integration_request_service == CANCEL_SERVICE:
		return cancel_at_partner(request.reference_docname)

	return send_again(request.reference_docname)


def cancel_here(note: str, comment: str) -> None:
	"""Discards a note the partner never took, with no call to the partner."""
	doc = frappe.get_doc(DELIVERY_NOTE, note)
	discard(doc)
	doc.add_comment("Info", comment)


def call_off_sends(note: str) -> None:
	"""Calls off the note's send call that waits or failed, so it is not tried again and shows no Retry."""
	for call in frappe.get_all(
		INTEGRATION_REQUEST,
		filters={
			"integration_request_service": SEND_SERVICE,
			"reference_doctype": DELIVERY_NOTE,
			"reference_docname": note,
			"status": ("in", (CALL_QUEUED, CALL_FAILED)),
		},
		pluck="name",
	):
		frappe.db.set_value(INTEGRATION_REQUEST, call, {"status": CALL_OFF, NEXT_TRY_FIELD: None})


def held_lines(so_details, but: str | None = None) -> dict[str, str]:
	"""The order lines of `so_details` that a draft partner note (other than `but`) holds, each with that note."""
	names = sorted(name for name in so_details if name)
	if not names:
		return {}

	rows = frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"so_detail": ("in", names), "parenttype": DELIVERY_NOTE},
		fields=["parent", "so_detail"],
	)
	parents = sorted({row.parent for row in rows if row.parent != but})
	if not parents:
		return {}

	# Frappe's discard sets only the note's own docstatus, so a discarded note's lines still read as drafts.
	live = set(
		frappe.get_all(
			DELIVERY_NOTE,
			filters={"name": ("in", parents), "docstatus": 0, NOTE_POINT_FIELD: ("is", "set")},
			pluck="name",
		)
	)
	return {row.so_detail: row.parent for row in rows if row.parent in live}


def check_order_cancel(doc, method=None) -> None:
	"""Sales Order `before_cancel`. The partner decides first: an order with a note the partner may hold is refused
	until the note is cancelled at the partner. A note the partner never took is discarded with the order."""
	held = []
	for name in sorted(set(held_lines(row.name for row in doc.get("items") or []).values())):
		note = note_values(name)
		lock_calls(note)
		note = note_values(name)
		if note.docstatus != 0:
			continue

		if note.get(PARTNER_STATUS_FIELD) in NEVER_TAKEN:
			cancel_here(name, _("Cancelled with the order."))
		else:
			held.append(f"{name} ({_(note.get(PARTNER_STATUS_FIELD))})")

	if held:
		frappe.throw(
			_("The partner has this order: use Cancel at partner on {0} first.").format(", ".join(held)),
			title=_("With the partner"),
		)


def check_held_lines(doc, method=None) -> None:
	"""Sales Order `validate` and `before_update_after_submit`. A line held by a draft partner note cannot be removed,
	changed in quantity or unit, or moved to another point, as Shopify does not let a merchant edit what a fulfillment
	service holds. Update Items changes and deletes a line before the order saves: `check_held_line_change`,
	`check_held_line_delete`."""
	before = doc.get_doc_before_save()
	if not before or before.docstatus != 1:
		return

	stored = {row.name: row for row in before.get("items") or []}
	now = {row.name: row for row in doc.get("items") or []}
	for name, note in held_lines(stored).items():
		new = now.get(name)
		if new is None or held_changed(stored[name], new):
			refuse_held(stored[name], note)


def held_changed(row, new) -> bool:
	return (new.get(POINT_FIELD), new.uom, flt(new.qty), flt(new.conversion_factor)) != (
		row.get(POINT_FIELD),
		row.uom,
		flt(row.qty),
		flt(row.conversion_factor),
	)


def check_held_line_change(doc, method=None) -> None:
	"""Sales Order Item `before_update_after_submit`, which Update Items runs on each line it changes: a line held by a
	draft partner note keeps its quantity and unit. Update Items saves the line before the order, so the order's
	`check_held_lines` finds the new quantity already saved; the rate may change."""
	before = doc.get_doc_before_save()
	if before and held_changed(before, doc):
		note = held_lines([doc.name]).get(doc.name)
		if note:
			refuse_held(doc, note)


def check_held_line_delete(doc, method=None) -> None:
	"""Sales Order Item `on_trash`, which Update Items runs on each line it removes: a line held by a draft partner
	note stays."""
	note = held_lines([doc.name]).get(doc.name)
	if note:
		refuse_held(doc, note)


def refuse_held(row, note: str) -> None:
	frappe.throw(
		_("Row {0} ({1}) is with the partner in {2}: use Cancel at partner first.").format(
			row.idx, row.item_code, note
		),
		title=_("With the partner"),
	)


def note_lines(note) -> dict[str, float]:
	"""The stock quantity of each order line on the note."""
	lines: dict[str, float] = {}
	for row in note.get("items") or []:
		lines[row.so_detail] = lines.get(row.so_detail, 0) + flt(row.stock_qty)

	return lines


def line_keys(note) -> list[tuple]:
	return sorted(
		(row.so_detail or "", row.item_code, row.uom or "", flt(row.qty), flt(row.conversion_factor))
		for row in note.get("items") or []
	)


def check_partner_note(doc, method=None) -> None:
	"""Delivery Note `validate`. Only Hub Core sets a note's partner fields, so a save keeps what is stored, even from
	a form opened before the send. A draft partner note's lines cannot change while it stands: the partner has them.
	Its submit (the partner shipped) may lower a line or leave one out, never add or raise one: `make_backorder` keeps
	the rest. And no other note may take a line a draft partner note holds."""
	before = doc.get_doc_before_save()
	if before and before.get(NOTE_POINT_FIELD):
		for field in NOTE_FIELDS:
			doc.set(field, before.get(field))

		if doc.docstatus == 0 and line_keys(doc) != line_keys(before):
			frappe.throw(
				_("{0} is with the partner: its lines cannot change. Use Cancel at partner first.").format(
					doc.name
				),
				title=_("With the partner"),
			)

		held = note_lines(before)
		if doc.docstatus == 1 and any(
			qty > held.get(line, 0) + TOLERANCE for line, qty in note_lines(doc).items()
		):
			frappe.throw(
				_("{0} can ship only what was sent to the partner.").format(doc.name),
				title=_("With the partner"),
			)

	held = held_lines({row.so_detail for row in doc.get("items") or []}, but=doc.name)
	for row in doc.get("items") or []:
		if row.so_detail in held:
			refuse_held(row, held[row.so_detail])


def check_note_delete(doc, method=None) -> None:
	"""Delivery Note `on_trash`: a draft partner note stays, as the record of the send. Cancel at partner discards it."""
	if doc.get(NOTE_POINT_FIELD) and doc.docstatus == 0:
		frappe.throw(
			_("{0} is a partner send: use Cancel at partner instead.").format(doc.name),
			title=_("With the partner"),
		)


def check_note_discard(doc, method=None) -> None:
	"""Delivery Note `before_discard`. A note the partner may hold is discarded only when the partner confirmed the
	cancel; one it never took may be discarded by a person too. Its send call is called off, and its status cleared:
	the discarded note is the cancelled send."""
	if not doc.get(NOTE_POINT_FIELD):
		return

	if not doc.flags.get(DISCARD_FLAG):
		lock_calls(doc)
		stored = note_values(doc.name)
		if stored.docstatus != 0 or stored.get(PARTNER_STATUS_FIELD) not in NEVER_TAKEN:
			frappe.throw(
				_("{0} is with the partner: use Cancel at partner first.").format(doc.name),
				title=_("With the partner"),
			)

	call_off_sends(doc.name)
	set_status(doc.name, None)


def make_backorder(doc, method=None) -> None:
	"""Delivery Note `on_submit`. When the partner shipped less than its note held, the rest becomes a new draft note
	of the same reference, still Sent: the partner still has it (Odoo's backorder). It is made as every work's note
	is (`actions.pick_sheet`), and holds no more than the rest."""
	before = doc.get_doc_before_save()
	if not doc.get(NOTE_POINT_FIELD) or not before:
		return

	shipped = note_lines(doc)
	rest = {
		line: qty - shipped.get(line, 0)
		for line, qty in note_lines(before).items()
		if qty - shipped.get(line, 0) > TOLERANCE
	}
	if not rest:
		return

	backorder = pick_sheet(order_of(doc), doc.get(NOTE_POINT_FIELD), set(rest))
	backorder.set("items", cap(backorder.get("items"), rest))
	if not backorder.get("items"):
		return

	backorder.set(NOTE_POINT_FIELD, doc.get(NOTE_POINT_FIELD))
	backorder.set(PARTNER_STATUS_FIELD, SENT)
	backorder.set(BACKORDER_FIELD, reference_of(doc))
	backorder.insert(ignore_permissions=True)
	doc.add_comment("Info", _("The partner shipped part: the rest is in {0}.").format(backorder.name))


def cap(rows: list, rest: dict[str, float]) -> list:
	"""The note lines, each lowered so an order line has no more than `rest` of it, in stock units."""
	left = dict(rest)
	kept = []
	for row in rows:
		take = min(flt(row.stock_qty), left.get(row.so_detail, 0))
		if take <= TOLERANCE:
			continue

		left[row.so_detail] -= take
		row.stock_qty = take
		row.qty = take / (flt(row.conversion_factor) or 1)
		row.idx = len(kept) + 1
		kept.append(row)

	return kept


def partner_notes_count(doc, method=None) -> None:
	"""Sales Order `onload`: how many partner notes the order has, for its Partner menu."""
	if doc.docstatus == 1:
		doc.set_onload("hub_erp_partner_notes", len(partner_notes(doc.name)))
