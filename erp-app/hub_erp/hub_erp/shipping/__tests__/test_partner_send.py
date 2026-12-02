# License: MIT

import copy
import json
from datetime import datetime, timedelta
from unittest import mock

import pytest

from hub_erp.shipping import partner_send as module
from hub_erp.shipping.types.partner_refused import PartnerRefused

NOW = datetime(2026, 11, 11, 9, 0)


class Row(dict):
	"""A record as the framework gives it: a dict whose keys read and write as attributes too."""

	__getattr__ = dict.get
	__setattr__ = dict.__setitem__

	def set(self, field, value):
		self[field] = value


class Thrown(Exception):
	"""What `frappe.throw` raises here."""


def line(name, item, point, stage, reserved=2, qty=2):
	return Row(
		name=name,
		idx=int(name[-1]),
		item_code=item,
		qty=qty,
		uom="Nos",
		stock_qty=qty,
		delivered_qty=0,
		conversion_factor=1,
		stock_reserved_qty=reserved,
		delivered_by_supplier=0,
		fulfillment_point=point,
		fulfillment_stage=stage,
	)


FILTER_CHECKS = {
	"=": lambda value, target: value == target,
	"in": lambda value, target: value in target,
	"is": lambda value, target: bool(value) == (target == "set"),
	"<=": lambda value, target: value is not None and value <= target,
	"<": lambda value, target: value is not None and value < target,
}


def matches(row, filters) -> bool:
	"""The framework's filters as the module writes them: a value, or ("in", values), ("is", "set"), ("<=", value) or
	("<", value)."""
	for field, wanted in filters.items():
		operator, target = wanted if isinstance(wanted, tuple) else ("=", wanted)

		if not FILTER_CHECKS[operator](row.get(field), target):
			return False

	return True


class Note(Row):
	"""A Delivery Note as the framework's Document has it: saved, submitted and discarded through the framework and the ERP, which
	run Hub Core's hooks (hooks.py) on the way, as a site would."""

	def get_doc_before_save(self):
		return self.get("_before")

	def insert(self, ignore_permissions=False):
		self.site.insert_note(self)
		return self

	def save(self):
		self.site.save_note(self)

	def submit(self):
		self.site.submit_note(self)

	def discard(self):
		self.site.discard_note(self)

	def add_comment(self, _kind, text):
		self.site.comments.append((self.name, text))


class Site:
	"""SO-1, submitted, with what the partner send reads: its lines, its Delivery Notes, the Integration Requests made so
	far, the comments and the Error Log. The company app has one send and one cancel function, which record each call;
	a test changes what they do with `send_answer` and `cancel_answer`: True (took it), None (not its partner), or an
	exception to raise. `clear_logs` is the framework's log clean-up (Log Settings)."""

	def __init__(self):
		self.order = Row(name="SO-1", docstatus=1, status="To Deliver and Bill")
		self.lines = [
			line("SO-1-line-1", "BOLT", "Ship queue", "Ready"),
			line("SO-1-line-2", "PIN", "Counter", "Ready for pickup"),
			line("SO-1-line-3", "NUT", "Partner ships", "With partner"),
			line("SO-1-line-4", "WASHER", "Partner ships", "With partner"),
			# A service line on the Partner point: nothing to reserve, nothing for the partner to ship.
			line("SO-1-line-5", "FITTING-SERVICE", "Partner ships", "With partner", reserved=0),
		]
		self.points = {
			"Partner ships": Row(name="Partner ships", partner="Acme 3PL"),
			"Other 3PL": Row(name="Other 3PL", partner="Beta 3PL"),
		}
		self.notes = {}
		self.calls = {}
		self.comments = []
		self.sent = []
		self.cancelled = []
		self.send_answer = True
		self.cancel_answer = True
		self.functions = {"hub_erp_partner_send": [self.send], "hub_erp_partner_cancel": [self.cancel]}

	def send(self, request, note, point):
		self.sent.append(
			(
				request.request_id,
				note.name,
				point.partner,
				[row["sales_order_item"] for row in json.loads(request.data)["lines"]],
			)
		)
		return self.answer(self.send_answer)

	def cancel(self, request, note, point):
		self.cancelled.append((request.request_id, note.name, point.partner))
		return self.answer(self.cancel_answer)

	@staticmethod
	def answer(value):
		if isinstance(value, Exception):
			raise value
		return value

	def call(self, note, service="Partner send"):
		"""The latest Integration Request of `service` on the note."""
		return [
			row
			for row in self.calls.values()
			if row.reference_docname == note and row.integration_request_service == service
		][-1]

	def note(self, name):
		return self.notes[name]

	def clear_logs(self):
		self.calls.clear()

	# The ERP: the draft note of a work's reserved stock, as `actions.pick_sheet` maps it.

	def pick_sheet(self, order, point, lines):
		assert order == "SO-1"
		return self.new_note(
			[
				Row(
					so_detail=row.name,
					item_code=row.item_code,
					qty=row.stock_reserved_qty,
					stock_qty=row.stock_reserved_qty,
					uom=row.uom,
					conversion_factor=1,
					warehouse="Stores - CO",
					against_sales_order=order,
				)
				for row in self.lines
				if row.name in lines and row.fulfillment_point == point and row.stock_reserved_qty > 0
			]
		)

	def new_note(self, items):
		note = Note(name=None, docstatus=0, status="Draft", items=items, flags=Row())
		object.__setattr__(note, "site", self)
		return note

	def load(self, name):
		"""The note as the framework loads it from the database."""
		stored = self.notes[name]
		note = self.new_note(copy.deepcopy(stored["items"]))
		note.update(
			{field: value for field, value in stored.items() if field not in ("items", "flags", "_before")}
		)
		return note

	def keep(self, note):
		self.notes[note.name] = Row(
			{
				field: copy.deepcopy(value)
				for field, value in note.items()
				if field not in ("flags", "_before")
			}
		)

	def insert_note(self, note):
		note["name"] = f"MAT-DN-{len(self.notes) + 1:05d}"
		module.check_partner_note(note)
		self.keep(note)

	def save_note(self, note):
		note["_before"] = self.load(note.name)
		module.check_partner_note(note)
		self.keep(note)

	def submit_note(self, note):
		"""The ERP's submit: the validate hooks, then the stock leaves and the reservation is used, then on_submit."""
		note["_before"] = self.load(note.name)
		note["docstatus"] = 1
		module.check_partner_note(note)
		self.keep(note)
		for row in note["items"]:
			ordered = next(order_line for order_line in self.lines if order_line.name == row.so_detail)
			ordered["delivered_qty"] += row.qty
			ordered["stock_reserved_qty"] -= row.stock_qty

		module.make_backorder(note)

	def discard_note(self, note):
		"""The framework's discard: only a draft, `before_discard`, the note's own docstatus, then the ERP's `on_discard`."""
		if self.notes[note.name]["docstatus"] != 0:
			raise Thrown("Only draft documents can be discarded")

		module.check_note_discard(note)
		self.notes[note.name].update(docstatus=2, status="Cancelled")

	def ship(self, name, **lowered):
		"""The integration submits the note with what the partner shipped: `lowered` gives a line's lower quantity."""
		note = self.load(name)
		for row in note["items"]:
			if row.so_detail in lowered:
				row.update(qty=lowered[row.so_detail], stock_qty=lowered[row.so_detail])

		note.submit()

	# What the module asks the framework.

	def get_all(self, doctype, filters=None, fields=None, pluck=None, order_by=None, limit=None, **_kwargs):
		if doctype == "Delivery Note Item":
			rows = [
				Row(item, parent=name, parenttype="Delivery Note")
				for name, note in self.notes.items()
				for item in note["items"]
			]
		elif doctype == "Delivery Note":
			rows = list(self.notes.values())
		else:
			rows = list(self.calls.values())

		rows = [row for row in rows if matches(row, filters or {})]
		if order_by == "creation desc":
			rows.reverse()
		rows = rows[:limit] if limit else rows
		if pluck:
			return [row[pluck] for row in rows]
		return [Row({field: row.get(field) for field in fields}) for row in rows]

	def get_value(self, doctype, name, fields=None, **_kwargs):
		if doctype == "Sales Order":
			return Row({field: self.order[field] for field in fields})
		if doctype == "Fulfillment Point":
			return self.points[name][fields]
		found = self.notes if doctype == "Delivery Note" else self.calls
		if name not in found:
			return None
		return Row({field: found[name].get(field) for field in fields})

	def set_value(self, doctype, name, field, value=None, **_kwargs):
		values = field if isinstance(field, dict) else {field: value}
		(self.notes if doctype == "Delivery Note" else self.calls)[name].update(values)

	def get_doc(self, doctype, name=None):
		if isinstance(doctype, dict):
			values = Row(doctype)
			values["insert"] = lambda **_kwargs: self.insert_call(values)
			return values
		if doctype == "Fulfillment Point":
			return self.points[name]
		if doctype == "Delivery Note":
			return self.load(name)
		return self.calls[name]

	def insert_call(self, values):
		values.update(name=f"IR-{len(self.calls) + 1}", tries=0, error="", next_try_at=None, modified=NOW)
		self.calls[values.name] = values
		return values


def raise_thrown(message, *_args, **_kwargs):
	raise Thrown(message)


@pytest.fixture
def site():
	site = Site()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value=0: float(value or 0)),
		mock.patch.object(module, "cint", side_effect=lambda value=0: int(value or 0)),
		mock.patch.object(module, "now_datetime", return_value=NOW),
		mock.patch.object(
			module, "add_to_date", side_effect=lambda when, minutes: when + timedelta(minutes=minutes)
		),
		mock.patch.object(module, "hook_functions", side_effect=lambda key: site.functions[key]),
		mock.patch.object(module, "order_lines", side_effect=lambda _name: site.lines),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "FITTING-SERVICE"),
		mock.patch.object(module, "pick_sheet", side_effect=site.pick_sheet),
		mock.patch.object(module, "run_soon") as run_soon,
	):
		frappe.get_all.side_effect = site.get_all
		frappe.db.get_value.side_effect = site.get_value
		frappe.db.set_value.side_effect = site.set_value
		frappe.get_doc.side_effect = site.get_doc
		frappe.throw.side_effect = raise_thrown
		site.frappe = frappe
		site.run_soon = run_soon
		yield site


def jobs(site, job):
	"""The keys each ask for `job` named."""
	return [call.args[1] for call in site.run_soon.call_args_list if call.args[0] == job]


def run_jobs(site):
	"""Runs the calls asked for since the last run, as the merged job does."""
	for names in jobs(site, module.CALL_JOB):
		for name in names:
			module.run_call(name, [])

	site.run_soon.reset_mock()


def works(site):
	"""The order's lines by point, as `orders.refresh_works` hands them over, with each work's stage."""
	by_point = {}
	for row in site.lines:
		by_point.setdefault(row.fulfillment_point, []).append(row)

	return by_point, {point: lines[0].fulfillment_stage for point, lines in by_point.items()}


def cancelled_at_partner(site, note):
	module.cancel_at_partner(note)
	run_jobs(site)


FIRST = "MAT-DN-00001"


# The stage refresh asks for the send job.


def test_a_partner_work_with_partner_and_a_reserved_line_not_sent_asks_the_send_job(site):
	module.ask_to_send("SO-1", *works(site))
	assert jobs(site, module.ORDER_JOB) == [["SO-1"]]


def test_a_partner_work_whose_lines_are_on_a_partner_send_asks_nothing(site):
	# A re-save or any later refresh of an order already sent.
	module.send_order("SO-1", [])
	site.run_soon.reset_mock()
	module.ask_to_send("SO-1", *works(site))
	assert jobs(site, module.ORDER_JOB) == []


def test_ship_and_pickup_work_asks_nothing(site):
	site.lines = site.lines[:2]
	module.ask_to_send("SO-1", *works(site))
	assert jobs(site, module.ORDER_JOB) == []


def test_with_no_send_function_no_job_is_asked(site):
	site.functions["hub_erp_partner_send"] = []
	module.ask_to_send("SO-1", *works(site))
	assert jobs(site, module.ORDER_JOB) == []


# The send job.


def test_the_partner_gets_one_draft_delivery_note_of_only_its_points_reserved_stock_lines(site):
	# Captain: the send is a proper record, the ERP's own Delivery Note, each line linked to its order line.
	module.send_order("SO-1", [])
	note = site.note(FIRST)
	assert site.sent == [(FIRST, FIRST, "Acme 3PL", ["SO-1-line-3", "SO-1-line-4"])]
	assert (note.docstatus, note.fulfillment_point, note.partner_status) == (0, "Partner ships", "Sent")
	assert [row.so_detail for row in note["items"]] == ["SO-1-line-3", "SO-1-line-4"]


def test_each_send_is_an_integration_request_on_the_note(site):
	module.send_order("SO-1", [])
	call = site.call(FIRST)
	assert (call.status, call.request_id, call.reference_doctype, call.reference_docname, call.tries) == (
		"Completed",
		FIRST,
		"Delivery Note",
		FIRST,
		1,
	)
	assert json.loads(call.data) == {
		"fulfillment_point": "Partner ships",
		"partner": "Acme 3PL",
		"sales_order": "SO-1",
		"lines": [
			{
				"sales_order_item": "SO-1-line-3",
				"item_code": "NUT",
				"qty": 2.0,
				"uom": "Nos",
				"warehouse": "Stores - CO",
			},
			{
				"sales_order_item": "SO-1-line-4",
				"item_code": "WASHER",
				"qty": 2.0,
				"uom": "Nos",
				"warehouse": "Stores - CO",
			},
		],
	}


def test_a_second_run_sends_nothing_again(site):
	module.send_order("SO-1", [])
	module.send_order("SO-1", [])
	assert len(site.sent) == 1
	assert list(site.notes) == [FIRST]


def test_with_part_shipments_a_short_line_waits_and_goes_alone_once_reserved(site):
	# Captain: only the lines with stock set aside go to the partner.
	site.lines[3]["stock_reserved_qty"] = 1
	module.send_order("SO-1", [])
	assert site.sent[0][3] == ["SO-1-line-3"]

	site.lines[3]["stock_reserved_qty"] = 2
	module.send_order("SO-1", [])
	assert site.sent[1] == ("MAT-DN-00002", "MAT-DN-00002", "Acme 3PL", ["SO-1-line-4"])


def test_a_partner_work_not_with_the_partner_is_not_sent(site):
	for row in site.lines[2:]:
		row["fulfillment_stage"] = "Awaiting payment"
	module.send_order("SO-1", [])
	assert site.notes == {}


def test_with_no_send_function_no_note_is_made(site):
	site.functions["hub_erp_partner_send"] = []
	module.send_order("SO-1", [])
	assert site.notes == {}


def test_a_function_for_another_partner_leaves_the_send_to_the_next(site):
	calls = []
	site.functions["hub_erp_partner_send"].insert(
		0, lambda _request, _note, point: calls.append(point.partner)
	)
	module.send_order("SO-1", [])
	assert calls == ["Acme 3PL"]
	assert site.note(FIRST).partner_status == "Sent"


def test_a_refusal_is_kept_with_the_partners_reason_and_not_tried_again(site):
	site.send_answer = PartnerRefused("Unknown item WASHER")
	module.send_order("SO-1", [])
	call = site.call(FIRST)
	assert site.note(FIRST).partner_status == "Refused"
	assert (call.status, call.error, call.next_try_at) == ("Failed", "Unknown item WASHER", None)
	assert site.comments == [(FIRST, "The partner said no: Unknown item WASHER")]


def test_a_failing_send_logs_the_error_on_the_note_and_tries_again_in_10_minutes(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	call = site.call(FIRST)
	assert site.note(FIRST).partner_status == "Send failed"
	assert (call.status, call.tries, call.error) == ("Failed", 1, "partner is down")
	assert call.next_try_at == datetime(2026, 11, 11, 9, 10)
	assert site.frappe.log_error.call_args.kwargs["reference_name"] == FIRST


def test_each_failed_try_waits_twice_as_long_and_the_sixth_is_the_last(site):
	# 10, 20, 40, 80 and 160 minutes after tries 1 to 5; none after the 6th.
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	waits = [site.call(FIRST).next_try_at]
	for _try in range(5):
		module.run_call("IR-1", [])
		waits.append(site.call(FIRST).next_try_at)

	minutes = [int((when - NOW).total_seconds() // 60) if when else None for when in waits]
	assert minutes == [10, 20, 40, 80, 160, None]
	assert site.call(FIRST).tries == 6


def test_the_scheduled_job_picks_the_failed_calls_that_are_due(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	module.retry_due()
	assert jobs(site, module.CALL_JOB) == [[]]

	site.calls["IR-1"]["next_try_at"] = NOW
	module.retry_due()
	assert jobs(site, module.CALL_JOB)[-1] == ["IR-1"]


def test_a_send_no_function_takes_is_a_failure(site):
	site.send_answer = None
	module.send_order("SO-1", [])
	assert site.note(FIRST).partner_status == "Send failed"
	assert site.call(FIRST).error == "No hub_erp_partner_send function took partner Acme 3PL."


# Send again, and Retry on the Integration Request.


def test_send_again_sends_a_failed_send_now_with_fresh_tries_under_the_same_reference(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	assert module.send_again(FIRST) == FIRST
	assert site.note(FIRST).partner_status == "Queued"
	assert jobs(site, module.CALL_JOB) == [["IR-1"]]

	run_jobs(site)
	assert (site.note(FIRST).partner_status, site.call(FIRST).tries) == ("Sent", 1)
	assert [sent[0] for sent in site.sent] == [FIRST, FIRST]


def test_retry_on_a_failed_send_sends_it_again_under_the_same_reference(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	module.retry(site.call(FIRST))
	run_jobs(site)
	assert site.note(FIRST).partner_status == "Sent"
	assert [sent[0] for sent in site.sent] == [FIRST, FIRST]
	assert list(site.calls) == ["IR-1"]


def test_retry_on_a_failed_cancel_asks_the_partner_again(site):
	module.send_order("SO-1", [])
	site.cancel_answer = TimeoutError("no answer")
	cancelled_at_partner(site, FIRST)
	site.cancel_answer = True
	module.retry(site.call(FIRST, "Partner cancel"))
	run_jobs(site)
	assert site.note(FIRST).status == "Cancelled"
	assert site.cancelled == [(FIRST, FIRST, "Acme 3PL"), (FIRST, FIRST, "Acme 3PL")]


def test_a_sent_note_cannot_be_sent_again(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown):
		module.send_again(FIRST)


def test_send_again_on_a_cancelled_send_sends_its_lines_left_on_the_point_in_a_new_note(site):
	# Cancel at the partner, move line 3 away and lower line 4 from 2 to 1: line 4 alone goes, for 1.
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	site.lines[2]["fulfillment_point"] = "Other 3PL"
	site.lines[3].update(qty=1, stock_qty=1, stock_reserved_qty=1)

	assert module.send_again(FIRST) == "MAT-DN-00002"
	run_jobs(site)
	assert site.sent[-1] == ("MAT-DN-00002", "MAT-DN-00002", "Acme 3PL", ["SO-1-line-4"])
	assert [row["qty"] for row in json.loads(site.call("MAT-DN-00002").data)["lines"]] == [1]
	# The cancelled send stays, as the discarded note.
	assert (site.note(FIRST).docstatus, site.note(FIRST).status) == (2, "Cancelled")


def test_a_line_cancelled_at_the_partner_and_moved_goes_to_its_new_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	site.lines[2]["fulfillment_point"] = "Other 3PL"
	module.send_order("SO-1", [])
	assert site.sent[-1] == ("MAT-DN-00002", "MAT-DN-00002", "Beta 3PL", ["SO-1-line-3"])


def test_a_cancelled_send_whose_lines_all_went_again_is_not_sent_again(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.send_again(FIRST)
	with pytest.raises(Thrown, match="left to send again"):
		module.send_again(FIRST)


def test_a_line_whose_send_was_cancelled_waits_for_send_again(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.send_order("SO-1", [])
	assert len(site.sent) == 1


# An order On Hold, Closed or not submitted sends nothing.


def test_a_failed_send_waits_while_the_order_is_on_hold_and_goes_when_it_is_back(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	site.order["status"] = "On Hold"
	module.run_call("IR-1", [])
	assert (site.note(FIRST).partner_status, site.call(FIRST).tries, len(site.sent)) == ("Send failed", 1, 1)

	site.order["status"] = "To Deliver and Bill"
	module.run_call("IR-1", [])
	assert (site.note(FIRST).partner_status, site.call(FIRST).tries) == ("Sent", 2)


def test_send_again_is_refused_while_the_order_is_closed_or_not_submitted(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	for change in ({"status": "Closed"}, {"docstatus": 2, "status": "Cancelled"}):
		site.order.update(change)
		with pytest.raises(Thrown, match="nothing is sent"):
			module.send_again(FIRST)


def test_a_cancel_still_goes_while_the_order_is_on_hold(site):
	module.send_order("SO-1", [])
	site.order["status"] = "On Hold"
	cancelled_at_partner(site, FIRST)
	assert site.note(FIRST).status == "Cancelled"


# Cancel at partner, and the order's own cancel.


def test_cancel_at_partner_asks_the_partner_and_a_yes_discards_the_note(site):
	module.send_order("SO-1", [])
	assert module.cancel_at_partner(FIRST) == "Cancelling"
	run_jobs(site)
	note = site.note(FIRST)
	assert site.cancelled == [(FIRST, FIRST, "Acme 3PL")]
	assert (note.docstatus, note.status, note.partner_status) == (2, "Cancelled", None)
	assert site.call(FIRST, "Partner cancel").status == "Completed"


def test_a_partner_that_has_shipped_refuses_the_cancel_and_the_note_stays(site):
	module.send_order("SO-1", [])
	site.cancel_answer = PartnerRefused("Already shipped")
	cancelled_at_partner(site, FIRST)
	assert (site.note(FIRST).docstatus, site.note(FIRST).partner_status) == (0, "Cancel refused")
	assert site.call(FIRST, "Partner cancel").error == "Already shipped"


def test_a_failed_cancel_is_tried_again(site):
	module.send_order("SO-1", [])
	site.cancel_answer = TimeoutError("no answer")
	cancelled_at_partner(site, FIRST)
	assert site.note(FIRST).partner_status == "Cancel failed"
	assert site.call(FIRST, "Partner cancel").next_try_at == datetime(2026, 11, 11, 9, 10)


def test_cancel_at_partner_after_a_failed_send_calls_the_send_off(site, monkeypatch):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	module.cancel_at_partner(FIRST)
	site.run_soon.reset_mock()
	monkeypatch.setattr(module.now_datetime, "return_value", NOW + timedelta(minutes=10))
	module.retry_due()
	assert jobs(site, module.CALL_JOB) == [[]]
	assert (site.call(FIRST).status, site.call(FIRST).next_try_at) == ("Cancelled", None)


def test_a_send_the_partner_refused_is_discarded_at_once_without_a_call(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	assert module.cancel_at_partner(FIRST) == "Cancelled"
	assert site.cancelled == []
	assert (site.note(FIRST).status, site.call(FIRST).status) == ("Cancelled", "Cancelled")


def test_an_order_whose_send_the_partner_holds_cannot_be_cancelled(site):
	# Captain: the partner decides first.
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_order_cancel(order_doc(site))


def test_an_order_cancels_when_its_send_was_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.check_order_cancel(order_doc(site))


def test_an_order_cancel_discards_a_send_the_partner_never_took(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	module.check_order_cancel(order_doc(site))
	assert site.note(FIRST).status == "Cancelled"


# The framework clears an Integration Request after the days a company sets (Log Settings); the order still works.


def test_after_the_log_is_cleared_the_order_still_waits_for_the_partner_and_cancels_at_it(site):
	module.send_order("SO-1", [])
	site.clear_logs()
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_order_cancel(order_doc(site))

	cancelled_at_partner(site, FIRST)
	assert site.cancelled == [(FIRST, FIRST, "Acme 3PL")]
	module.check_order_cancel(order_doc(site))


def test_after_the_log_is_cleared_a_refused_send_is_sent_again_under_its_reference(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	site.clear_logs()
	site.send_answer = True
	module.send_again(FIRST)
	run_jobs(site)
	assert site.sent[-1] == (FIRST, FIRST, "Acme 3PL", ["SO-1-line-3", "SO-1-line-4"])
	assert site.note(FIRST).partner_status == "Sent"


# The partner ships: the integration submits the note.


def test_the_partner_ships_the_whole_note_and_the_send_is_the_submitted_note(site):
	module.send_order("SO-1", [])
	site.ship(FIRST)
	assert site.note(FIRST).docstatus == 1
	assert [row.delivered_qty for row in site.lines[2:4]] == [2, 2]
	assert list(site.notes) == [FIRST]


def test_the_partner_ships_part_and_the_rest_is_a_new_draft_note_under_the_same_reference(site):
	# Odoo's backorder: the partner still has the rest, so it is Sent, and its calls carry the first note's reference.
	module.send_order("SO-1", [])
	site.ship(FIRST, **{"SO-1-line-4": 0.5})
	rest = site.note("MAT-DN-00002")
	assert (rest.docstatus, rest.partner_status, rest.partner_backorder_of) == (0, "Sent", FIRST)
	assert [(row.so_detail, row.qty) for row in rest["items"]] == [("SO-1-line-4", 1.5)]

	cancelled_at_partner(site, "MAT-DN-00002")
	assert site.cancelled == [(FIRST, "MAT-DN-00002", "Acme 3PL")]


def test_the_rest_of_a_part_ship_holds_no_more_than_the_partner_was_sent(site):
	# Stock reserved for the line after the send was never sent to the partner.
	module.send_order("SO-1", [])
	site.lines[3]["stock_reserved_qty"] = 5
	site.ship(FIRST, **{"SO-1-line-4": 0.5})
	assert [(row.so_detail, row.qty) for row in site.note("MAT-DN-00002")["items"]] == [("SO-1-line-4", 1.5)]


def test_a_ship_cannot_ship_more_than_was_sent(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="only what was sent"):
		site.ship(FIRST, **{"SO-1-line-4": 3})


def test_a_cancel_left_waiting_for_a_shipped_note_is_called_off(site):
	module.send_order("SO-1", [])
	module.cancel_at_partner(FIRST)
	site.ship(FIRST)
	run_jobs(site)
	assert site.cancelled == []
	assert site.call(FIRST, "Partner cancel").status == "Cancelled"


# The note the partner has.


def test_a_partner_notes_lines_cannot_change_while_the_partner_has_them(site):
	module.send_order("SO-1", [])
	note = site.load(FIRST)
	note["items"][1]["qty"] = 1
	with pytest.raises(Thrown, match="with the partner"):
		note.save()


def test_a_save_from_a_form_opened_before_the_send_went_keeps_where_it_stands(site):
	# The form was opened while the send was Queued; the job has sent it since.
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	form = site.load(FIRST)
	site.send_answer = True
	module.send_again(FIRST)
	run_jobs(site)
	form["lr_no"] = "1Z999"
	form.save()
	assert site.note(FIRST).partner_status == "Sent"


def test_a_partner_send_cannot_be_deleted(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_note_delete(site.load(FIRST))


def test_a_person_cannot_discard_a_send_the_partner_may_hold(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="Cancel at partner"):
		site.load(FIRST).discard()


def test_a_person_may_discard_a_send_the_partner_refused_and_its_send_is_called_off(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	site.load(FIRST).discard()
	assert (site.note(FIRST).status, site.call(FIRST).status) == ("Cancelled", "Cancelled")


def test_a_discard_from_a_form_opened_while_the_send_was_queued_is_refused_once_the_partner_took_it(site):
	# The form was opened while the send waited in the queue; the job sent it and the partner took it since.
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	module.send_again(FIRST)
	opened = site.load(FIRST)
	run_jobs(site)

	with pytest.raises(Thrown, match="Cancel at partner"):
		opened.discard()

	assert (site.note(FIRST).docstatus, site.call(FIRST).status) == (0, "Completed")


def test_no_other_note_may_take_a_line_the_partner_has(site):
	# The ERP maps a second note from the order for the same line; the partner's note holds it.
	module.send_order("SO-1", [])
	second = site.new_note([Row(so_detail="SO-1-line-3", item_code="NUT", qty=2, stock_qty=2, idx=1)])
	with pytest.raises(Thrown, match="with the partner in MAT-DN-00001"):
		second.insert()


def test_a_line_of_a_cancelled_send_may_go_on_another_note(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	site.new_note([Row(so_detail="SO-1-line-3", item_code="NUT", qty=2, stock_qty=2, idx=1)]).insert()
	assert "MAT-DN-00002" in site.notes


# The order's lines the partner has.


def order_doc(site):
	return Row(name="SO-1", docstatus=1, items=[Row(row) for row in site.lines])


def edited(site, change):
	"""The order as a save sees it after `change` on its lines; the lines before are the doc before save."""
	before = order_doc(site)
	after = order_doc(site)
	change(after["items"])
	after["get_doc_before_save"] = lambda: before
	return after


def test_a_held_line_cannot_change_quantity_move_or_go(site):
	module.send_order("SO-1", [])
	for change in (
		lambda items: items[2].update(qty=1),
		lambda items: items[2].update(fulfillment_point="Ship queue"),
		lambda items: items[2].update(uom="Box", conversion_factor=12),
		lambda items: items.pop(2),
	):
		with pytest.raises(Thrown, match="with the partner"):
			module.check_held_lines(edited(site, change))


def test_a_line_of_a_cancelled_send_may_move(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.check_held_lines(edited(site, lambda items: items[2].update(fulfillment_point="Other 3PL")))


def saved_line(site, index, change):
	"""A line as Update Items saves it on its own, before the order: the line as it was is its doc before save."""
	row = Row(site.lines[index], idx=index + 1)
	before = Row(row)
	row["get_doc_before_save"] = lambda: before
	change(row)
	return row


def test_update_items_cannot_change_the_quantity_or_unit_of_a_held_line(site):
	# Update Items saves the line before the order, so the order's own check sees the quantity already changed.
	module.send_order("SO-1", [])
	for change in (
		lambda row: row.update(qty=5),
		lambda row: row.update(qty=1),
		lambda row: row.update(uom="Box", conversion_factor=12),
	):
		with pytest.raises(Thrown, match="with the partner"):
			module.check_held_line_change(saved_line(site, 2, change))


def test_update_items_changes_the_rate_of_a_held_line(site):
	module.send_order("SO-1", [])
	module.check_held_line_change(saved_line(site, 2, lambda row: row.update(rate=9)))


def test_update_items_changes_the_quantity_of_a_line_the_partner_does_not_hold(site):
	module.send_order("SO-1", [])
	module.check_held_line_change(saved_line(site, 0, lambda row: row.update(qty=9)))


def test_update_items_changes_the_quantity_of_a_line_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.check_held_line_change(saved_line(site, 2, lambda row: row.update(qty=9)))


def test_update_items_cannot_delete_a_held_line(site):
	# Update Items deletes a removed line on its own, before the order saves.
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="with the partner"):
		module.check_held_line_delete(site.lines[2])


def test_update_items_deletes_a_line_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, FIRST)
	module.check_held_line_delete(site.lines[2])
