# License: MIT

import json
from datetime import datetime, timedelta
from unittest import mock

import pytest

from hub_erp.shipping import partner_send as module
from hub_erp.shipping.types.partner_refused import PartnerRefused

NOW = datetime(2026, 11, 11, 9, 0)


class Row(dict):
	"""A record as Frappe gives it: a dict whose keys read as attributes too."""

	__getattr__ = dict.get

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
		fulfillment_partner_request=None,
		fulfillment_partner_status=None,
	)


FILTER_CHECKS = {
	"=": lambda value, target: value == target,
	"in": lambda value, target: value in target,
	"<=": lambda value, target: value is not None and value <= target,
	"<": lambda value, target: value is not None and value < target,
}


def matches(row, filters) -> bool:
	"""Frappe's filters as the module writes them: a value, or ("in", values), ("<=", value) or ("<", value)."""
	for field, wanted in filters.items():
		operator, target = wanted if isinstance(wanted, tuple) else ("=", wanted)

		if not FILTER_CHECKS[operator](row.get(field), target):
			return False

	return True


def on_order(filters) -> dict:
	"""Line filters, which name SO-1 as the parent: every line here is SO-1's."""
	assert (filters["parent"], filters.get("parenttype", "Sales Order")) == ("SO-1", "Sales Order")
	return {field: value for field, value in filters.items() if field not in ("parent", "parenttype")}


class Site:
	"""SO-1, submitted, with what the job reads: its lines, the Integration Requests made so far, the comments on the
	order and the Error Log. The company app has one send and one cancel function, which record each call; a test changes
	what they do with `send_answer` and `cancel_answer`: True (took it), None (not its partner), or an exception to
	raise. `clear_logs` is Frappe's 90-day log clean-up."""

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
		self.calls = {}
		self.made = 0
		self.references = 0
		self.comments = []
		self.sent = []
		self.cancelled = []
		self.send_answer = True
		self.cancel_answer = True
		self.functions = {"hub_erp_partner_send": [self.send], "hub_erp_partner_cancel": [self.cancel]}

	def send(self, request, order, point):
		self.sent.append(
			(
				request.request_id,
				order.name,
				point.partner,
				[row["sales_order_item"] for row in json.loads(request.data)["lines"]],
			)
		)
		return self.answer(self.send_answer)

	def cancel(self, request, order, point):
		self.cancelled.append((request.request_id, point.partner))
		return self.answer(self.cancel_answer)

	@staticmethod
	def answer(value):
		if isinstance(value, Exception):
			raise value
		return value

	def call(self, reference, service="Partner send"):
		"""The latest Integration Request of the request `reference` for `service`."""
		return [
			row
			for row in self.calls.values()
			if row.request_id == reference and row.integration_request_service == service
		][-1]

	def status(self, reference):
		"""Where the request stands, as its lines say."""
		return {
			row.fulfillment_partner_status
			for row in self.lines
			if row.fulfillment_partner_request == reference
		}

	def lines_of(self, reference):
		return [row.name for row in self.lines if row.fulfillment_partner_request == reference]

	def clear_logs(self):
		self.calls.clear()

	# What the module asks Frappe.

	def get_all(self, doctype, filters=None, pluck=None, order_by=None, limit=None, **_kwargs):
		rows = [row for row in self.calls.values() if matches(row, filters)]
		if order_by == "creation desc":
			rows.reverse()
		rows = rows[:limit] if limit else rows
		return [row[pluck] for row in rows] if pluck else rows

	def get_value(self, doctype, name, fields=None, **_kwargs):
		if doctype == "Sales Order":
			return Row({field: self.order[field] for field in fields})
		if doctype == "Fulfillment Point":
			return self.points[name][fields]
		if doctype == "Sales Order Item":
			found = [row for row in self.lines if matches(row, on_order(name))]
			return found[0][fields] if found else None
		if name not in self.calls:
			return None
		return Row({field: self.calls[name].get(field) for field in fields})

	def set_value(self, doctype, name, field, value=None, **_kwargs):
		values = field if isinstance(field, dict) else {field: value}
		if doctype == "Integration Request":
			self.calls[name].update(values)
		elif isinstance(name, dict):
			for row in self.lines:
				if matches(row, on_order(name)):
					row.update(values)
		else:
			next(row for row in self.lines if row.name == name).update(values)

	def get_doc(self, doctype, name=None):
		if isinstance(doctype, dict):
			values = Row(doctype)
			values["insert"] = lambda **_kwargs: self.insert(values)
			return values
		if doctype == "Sales Order":
			return Row(self.order, add_comment=lambda _kind, text: self.comments.append(text))
		if doctype == "Fulfillment Point":
			return self.points[name]
		return self.calls[name]

	def insert(self, values):
		self.made += 1
		values.update(name=f"IR-{self.made}", tries=0, error="", next_try_at=None, modified=NOW)
		self.calls[values.name] = values
		return values

	def make_autoname(self, series):
		assert series == "PREQ-.#####"
		self.references += 1
		return f"PREQ-{self.references:05d}"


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
		mock.patch.object(module, "make_autoname", side_effect=site.make_autoname),
		mock.patch.object(module, "hook_functions", side_effect=lambda key: site.functions[key]),
		mock.patch.object(module, "order_lines", side_effect=lambda _name: site.lines),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "FITTING-SERVICE"),
		mock.patch.object(module, "run_soon") as run_soon,
	):
		frappe.get_all.side_effect = site.get_all
		frappe.db.get_value.side_effect = site.get_value
		frappe.db.set_value.side_effect = site.set_value
		frappe.get_doc.side_effect = site.get_doc
		frappe.throw.side_effect = raise_thrown
		frappe.session.user = "ann@example.com"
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


def cancelled_at_partner(site, reference):
	module.cancel_at_partner("SO-1", reference)
	run_jobs(site)


# The stage refresh asks for the send job.


def test_a_partner_work_with_partner_and_a_reserved_line_not_sent_asks_the_send_job(site):
	module.ask_to_send("SO-1", *works(site))
	assert jobs(site, module.ORDER_JOB) == [["SO-1"]]


def test_a_partner_work_whose_lines_are_with_a_request_asks_nothing(site):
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


def test_the_partner_gets_one_request_with_only_its_points_reserved_stock_lines(site):
	module.send_order("SO-1", [])
	assert site.sent == [("PREQ-00001", "SO-1", "Acme 3PL", ["SO-1-line-3", "SO-1-line-4"])]
	assert site.status("PREQ-00001") == {"Sent"}
	assert site.lines_of("PREQ-00001") == ["SO-1-line-3", "SO-1-line-4"]


def test_each_send_is_an_integration_request_on_the_order(site):
	module.send_order("SO-1", [])
	call = site.call("PREQ-00001")
	assert (call.status, call.reference_doctype, call.reference_docname, call.tries) == (
		"Completed",
		"Sales Order",
		"SO-1",
		1,
	)
	assert json.loads(call.data) == {
		"fulfillment_point": "Partner ships",
		"partner": "Acme 3PL",
		"lines": [
			{"sales_order_item": "SO-1-line-3", "item_code": "NUT", "qty": 2.0, "uom": "Nos"},
			{"sales_order_item": "SO-1-line-4", "item_code": "WASHER", "qty": 2.0, "uom": "Nos"},
		],
	}


def test_a_second_run_sends_nothing_again(site):
	module.send_order("SO-1", [])
	module.send_order("SO-1", [])
	assert len(site.sent) == 1
	assert list(site.calls) == ["IR-1"]


def test_with_part_shipments_a_short_line_waits_and_goes_alone_once_reserved(site):
	# Captain: only the lines with stock set aside go to the partner.
	site.lines[3]["stock_reserved_qty"] = 1
	module.send_order("SO-1", [])
	assert site.sent[0][3] == ["SO-1-line-3"]

	site.lines[3]["stock_reserved_qty"] = 2
	module.send_order("SO-1", [])
	assert (site.sent[1][0], site.sent[1][3]) == ("PREQ-00002", ["SO-1-line-4"])


def test_a_partner_work_not_with_the_partner_is_not_sent(site):
	for row in site.lines[2:]:
		row["fulfillment_stage"] = "Awaiting payment"
	module.send_order("SO-1", [])
	assert site.calls == {}


def test_with_no_send_function_no_request_is_made(site):
	site.functions["hub_erp_partner_send"] = []
	module.send_order("SO-1", [])
	assert site.calls == {}


def test_a_function_for_another_partner_leaves_the_request_to_the_next(site):
	calls = []
	site.functions["hub_erp_partner_send"].insert(
		0, lambda _request, _order, point: calls.append(point.partner)
	)
	module.send_order("SO-1", [])
	assert calls == ["Acme 3PL"]
	assert site.status("PREQ-00001") == {"Sent"}


def test_a_refusal_is_kept_with_the_partners_reason_and_not_tried_again(site):
	site.send_answer = PartnerRefused("Unknown item WASHER")
	module.send_order("SO-1", [])
	call = site.call("PREQ-00001")
	assert site.status("PREQ-00001") == {"Refused"}
	assert (call.status, call.error, call.next_try_at) == ("Failed", "Unknown item WASHER", None)
	assert site.comments == ["PREQ-00001: the partner said no: Unknown item WASHER"]


def test_a_failing_send_leaves_the_order_logs_the_error_and_tries_again_in_10_minutes(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	call = site.call("PREQ-00001")
	assert site.status("PREQ-00001") == {"Send failed"}
	assert (call.status, call.tries, call.error) == ("Failed", 1, "partner is down")
	assert call.next_try_at == datetime(2026, 11, 11, 9, 10)
	assert site.frappe.log_error.call_args.kwargs["reference_name"] == "SO-1"


def test_each_failed_try_waits_twice_as_long_and_the_sixth_is_the_last(site):
	# 10, 20, 40, 80 and 160 minutes after tries 1 to 5; none after the 6th.
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	waits = [site.call("PREQ-00001").next_try_at]
	for _try in range(5):
		module.run_call("IR-1", [])
		waits.append(site.call("PREQ-00001").next_try_at)

	minutes = [int((when - NOW).total_seconds() // 60) if when else None for when in waits]
	assert minutes == [10, 20, 40, 80, 160, None]
	assert site.call("PREQ-00001").tries == 6


def test_the_scheduled_job_picks_the_failed_calls_that_are_due(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	module.retry_due()
	assert jobs(site, module.CALL_JOB) == [[]]

	site.calls["IR-1"]["next_try_at"] = NOW
	module.retry_due()
	assert jobs(site, module.CALL_JOB)[-1] == ["IR-1"]


def test_a_request_no_function_takes_is_a_failure(site):
	site.send_answer = None
	module.send_order("SO-1", [])
	assert site.status("PREQ-00001") == {"Send failed"}
	assert site.call("PREQ-00001").error == "No hub_erp_partner_send function took partner Acme 3PL."


# Send again, and Retry on the Integration Request.


def test_send_again_sends_a_failed_request_now_with_fresh_tries_under_the_same_reference(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	assert module.send_again("SO-1", "PREQ-00001") == "PREQ-00001"
	assert site.status("PREQ-00001") == {"Queued"}
	assert jobs(site, module.CALL_JOB) == [["IR-1"]]

	run_jobs(site)
	assert (site.status("PREQ-00001"), site.call("PREQ-00001").tries) == ({"Sent"}, 1)
	assert [sent[0] for sent in site.sent] == ["PREQ-00001", "PREQ-00001"]


def test_retry_on_a_failed_send_sends_it_again_under_the_same_reference(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	module.retry(site.call("PREQ-00001"))
	run_jobs(site)
	assert site.status("PREQ-00001") == {"Sent"}
	assert [sent[0] for sent in site.sent] == ["PREQ-00001", "PREQ-00001"]
	assert list(site.calls) == ["IR-1"]


def test_retry_on_a_failed_cancel_asks_the_partner_again(site):
	module.send_order("SO-1", [])
	site.cancel_answer = TimeoutError("no answer")
	cancelled_at_partner(site, "PREQ-00001")
	site.cancel_answer = True
	module.retry(site.call("PREQ-00001", "Partner cancel"))
	run_jobs(site)
	assert site.status("PREQ-00001") == {"Cancelled"}
	assert site.cancelled == [("PREQ-00001", "Acme 3PL"), ("PREQ-00001", "Acme 3PL")]


def test_a_sent_request_cannot_be_sent_again(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown):
		module.send_again("SO-1", "PREQ-00001")


def test_send_again_on_a_cancelled_request_sends_its_lines_left_on_the_point_as_the_order_has_them_now(site):
	# Cancel at the partner, move line 3 away and lower line 4 from 2 to 1: line 4 alone goes, for 1.
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	saved(site, edited(site, lambda items: items[2].update(fulfillment_point="Other 3PL")))
	site.lines[3].update(qty=1, stock_qty=1, stock_reserved_qty=1)

	assert module.send_again("SO-1", "PREQ-00001") == "PREQ-00002"
	run_jobs(site)
	assert site.sent[-1] == ("PREQ-00002", "SO-1", "Acme 3PL", ["SO-1-line-4"])
	assert [row["qty"] for row in json.loads(site.call("PREQ-00002").data)["lines"]] == [1]
	assert site.call("PREQ-00001", "Partner cancel").status == "Completed"

	module.send_order("SO-1", [])
	assert site.sent[-1] == ("PREQ-00003", "SO-1", "Beta 3PL", ["SO-1-line-3"])


def test_a_cancelled_request_whose_lines_all_left_is_not_sent_again(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.send_again("SO-1", "PREQ-00001")
	with pytest.raises(Thrown, match="has no partner request"):
		module.send_again("SO-1", "PREQ-00001")


def test_a_line_whose_request_was_cancelled_waits_for_send_again(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.send_order("SO-1", [])
	assert len(site.sent) == 1


# An order On Hold, Closed or not submitted sends nothing.


def test_a_failed_send_waits_while_the_order_is_on_hold_and_goes_when_it_is_back(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	site.order["status"] = "On Hold"
	module.run_call("IR-1", [])
	assert (site.status("PREQ-00001"), site.call("PREQ-00001").tries, len(site.sent)) == (
		{"Send failed"},
		1,
		1,
	)

	site.order["status"] = "To Deliver and Bill"
	module.run_call("IR-1", [])
	assert (site.status("PREQ-00001"), site.call("PREQ-00001").tries) == ({"Sent"}, 2)


def test_send_again_is_refused_while_the_order_is_closed_or_not_submitted(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	for change in ({"status": "Closed"}, {"docstatus": 2, "status": "Cancelled"}):
		site.order.update(change)
		with pytest.raises(Thrown, match="nothing is sent"):
			module.send_again("SO-1", "PREQ-00001")


def test_a_cancel_still_goes_while_the_order_is_on_hold(site):
	module.send_order("SO-1", [])
	site.order["status"] = "On Hold"
	cancelled_at_partner(site, "PREQ-00001")
	assert site.status("PREQ-00001") == {"Cancelled"}


# Cancel at partner, and the order's own cancel.


def test_cancel_at_partner_asks_the_partner_and_a_yes_cancels_the_request(site):
	module.send_order("SO-1", [])
	assert module.cancel_at_partner("SO-1", "PREQ-00001") == "Cancelling"
	run_jobs(site)
	assert site.cancelled == [("PREQ-00001", "Acme 3PL")]
	assert site.status("PREQ-00001") == {"Cancelled"}
	assert site.call("PREQ-00001", "Partner cancel").status == "Completed"


def test_a_partner_that_has_shipped_refuses_the_cancel(site):
	module.send_order("SO-1", [])
	site.cancel_answer = PartnerRefused("Already shipped")
	cancelled_at_partner(site, "PREQ-00001")
	assert site.status("PREQ-00001") == {"Cancel refused"}
	assert site.call("PREQ-00001", "Partner cancel").error == "Already shipped"


def test_a_failed_cancel_is_tried_again(site):
	module.send_order("SO-1", [])
	site.cancel_answer = TimeoutError("no answer")
	cancelled_at_partner(site, "PREQ-00001")
	assert site.status("PREQ-00001") == {"Cancel failed"}
	assert site.call("PREQ-00001", "Partner cancel").next_try_at == datetime(2026, 11, 11, 9, 10)


def test_cancel_at_partner_after_a_failed_send_calls_the_send_off(site, monkeypatch):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	module.cancel_at_partner("SO-1", "PREQ-00001")
	site.run_soon.reset_mock()
	monkeypatch.setattr(module.now_datetime, "return_value", NOW + timedelta(minutes=10))
	module.retry_due()
	assert jobs(site, module.CALL_JOB) == [[]]
	assert (site.call("PREQ-00001").status, site.call("PREQ-00001").next_try_at) == ("Cancelled", None)


def test_a_request_the_partner_refused_is_cancelled_at_once_without_a_call(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	assert module.cancel_at_partner("SO-1", "PREQ-00001") == "Cancelled"
	assert site.cancelled == []
	assert site.call("PREQ-00001").status == "Cancelled"


def test_an_order_whose_work_the_partner_holds_cannot_be_cancelled(site):
	# Captain: the partner decides first.
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_order_cancel(order_doc(site))


def test_an_order_cancels_when_its_request_was_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.check_order_cancel(order_doc(site))


def test_an_order_cancel_cancels_a_request_the_partner_never_took(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	doc = order_doc(site)
	module.check_order_cancel(doc)
	assert site.status("PREQ-00001") == {"Cancelled"}
	# The cancel saves the order's lines as the doc has them.
	assert {row.fulfillment_partner_status for row in doc["items"][2:4]} == {"Cancelled"}


# Frappe clears an Integration Request after 90 days (Log Settings); the order still works.


def test_after_the_log_is_cleared_a_sent_line_is_not_sent_again(site):
	module.send_order("SO-1", [])
	site.clear_logs()
	module.send_order("SO-1", [])
	assert len(site.sent) == 1


def test_after_the_log_is_cleared_the_order_still_waits_for_the_partner_and_cancels_at_it(site):
	module.send_order("SO-1", [])
	site.clear_logs()
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_order_cancel(order_doc(site))

	cancelled_at_partner(site, "PREQ-00001")
	assert site.cancelled == [("PREQ-00001", "Acme 3PL")]
	module.check_order_cancel(order_doc(site))


def test_after_the_log_is_cleared_a_refused_request_is_sent_again_under_its_reference(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	site.clear_logs()
	site.send_answer = True
	module.send_again("SO-1", "PREQ-00001")
	run_jobs(site)
	assert site.sent[-1] == ("PREQ-00001", "SO-1", "Acme 3PL", ["SO-1-line-3", "SO-1-line-4"])
	assert site.status("PREQ-00001") == {"Sent"}


# Lines the partner holds.


def order_doc(site):
	return Row(name="SO-1", items=[Row(row) for row in site.lines])


def edited(site, change):
	"""The order as a save sees it after `change` on its lines; the lines before are the doc before save."""
	before = Row(items=[Row(row) for row in site.lines])
	after = Row(items=[Row(row) for row in site.lines])
	change(after["items"])
	after["get_doc_before_save"] = lambda: before
	return after


def saved(site, doc):
	"""Runs the order's checks and stores its lines as the save would."""
	module.check_held_lines(doc)
	site.lines = [Row(row) for row in doc["items"]]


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


def test_a_save_from_a_form_opened_before_the_send_keeps_the_lines_request(site):
	# The form was opened before the job linked the lines; its save must not free them.
	doc = edited(site, lambda _items: None)
	module.send_order("SO-1", [])
	before = Row(items=[Row(row) for row in site.lines])
	doc["get_doc_before_save"] = lambda: before
	saved(site, doc)
	assert site.status("PREQ-00001") == {"Sent"}

	module.send_order("SO-1", [])
	assert len(site.sent) == 1


def test_a_line_cancelled_at_the_partner_moves_and_goes_to_its_new_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	saved(site, edited(site, lambda items: items[2].update(fulfillment_point="Other 3PL")))

	module.send_order("SO-1", [])
	assert site.sent[-1] == ("PREQ-00002", "SO-1", "Beta 3PL", ["SO-1-line-3"])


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
	cancelled_at_partner(site, "PREQ-00001")
	module.check_held_line_change(saved_line(site, 2, lambda row: row.update(qty=9)))


def test_update_items_cannot_delete_a_held_line(site):
	# Update Items deletes a removed line on its own, before the order saves.
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="with the partner"):
		module.check_held_line_delete(site.lines[2])


def test_update_items_deletes_a_line_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.check_held_line_delete(site.lines[2])
