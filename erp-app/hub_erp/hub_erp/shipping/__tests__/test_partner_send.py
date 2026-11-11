# License: MIT

from datetime import datetime, timedelta
from unittest import mock

import pytest

from hub_erp.shipping import partner_send as module
from hub_erp.shipping.types.partner_refused import PartnerRefused

NOW = datetime(2026, 11, 11, 9, 0)


class Row(dict):
	"""A record as Frappe gives it: a dict whose keys read as attributes too."""

	__getattr__ = dict.get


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
	)


class Site:
	"""SO-1, submitted, with what the job reads: its lines, the Partner Requests made so far, the comments on the order
	and the Error Log. The company app has one send and one cancel function, which record each call; a test changes what
	they do with `send_answer` and `cancel_answer`: True (took it), None (not its partner), or an exception to raise."""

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
		self.requests = {}
		self.comments = []
		self.sent = []
		self.cancelled = []
		self.send_answer = True
		self.cancel_answer = True
		self.functions = {"hub_erp_partner_send": [self.send], "hub_erp_partner_cancel": [self.cancel]}

	def send(self, request, order, point):
		self.sent.append(
			(request.name, order.name, point.partner, [row.sales_order_item for row in request.lines])
		)
		return self.answer(self.send_answer)

	def cancel(self, request, order, point):
		self.cancelled.append((request.name, point.partner))
		return self.answer(self.cancel_answer)

	@staticmethod
	def answer(value):
		if isinstance(value, Exception):
			raise value
		return value

	def request(self, name):
		return self.requests[name]

	def lines_of(self, name):
		return [row.name for row in self.lines if row.fulfillment_partner_request == name]

	# What the module asks Frappe.

	def get_all(self, doctype, filters=None, fields=None, pluck=None, **_kwargs):
		if doctype == "Partner Request" and "name" in filters:
			rows = [self.requests[name] for name in filters["name"][1] if name in self.requests]
		elif doctype == "Partner Request":
			rows = [
				row
				for row in self.requests.values()
				if row.sales_order == filters["sales_order"] and row.status != "Cancelled"
			]

		return [row[pluck] for row in rows] if pluck else rows

	def get_value(self, doctype, name, fields=None, **_kwargs):
		if doctype == "Sales Order":
			return Row({field: self.order[field] for field in fields})
		if doctype == "Fulfillment Point":
			return self.points[name][fields]
		if name not in self.requests:
			return None
		if isinstance(fields, str):
			return self.requests[name][fields]
		return Row({field: self.requests[name].get(field) for field in fields})

	def set_value(self, doctype, name, field, value=None, **_kwargs):
		if doctype == "Partner Request":
			self.requests[name].update(field)
		else:
			next(row for row in self.lines if row.name == name)[field] = value

	def get_doc(self, doctype, name=None):
		if isinstance(doctype, dict):
			values = Row(doctype, tries=0, last_error="", next_try_at=None)
			values["lines"] = [Row(row) for row in values["lines"]]
			values["insert"] = lambda **_kwargs: self.insert(values)
			return values
		if doctype == "Sales Order":
			return Row(self.order, add_comment=lambda _kind, text: self.comments.append(text))
		if doctype == "Fulfillment Point":
			return self.points[name]
		return self.requests[name]

	def insert(self, values):
		values["name"] = f"PREQ-{len(self.requests) + 1:05d}"
		self.requests[values["name"]] = values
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
		mock.patch.object(module, "get_link_to_form", side_effect=lambda _doctype, name: name),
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


def works(site):
	"""The order's lines by point, as `orders.refresh_works` hands them over, with each work's stage."""
	by_point = {}
	for row in site.lines:
		by_point.setdefault(row.fulfillment_point, []).append(row)

	return by_point, {point: lines[0].fulfillment_stage for point, lines in by_point.items()}


def cancelled_at_partner(site, name):
	module.cancel_at_partner(name)
	module.run_request(name, [])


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
	assert site.request("PREQ-00001").status == "Sent"
	assert site.lines_of("PREQ-00001") == ["SO-1-line-3", "SO-1-line-4"]


def test_a_second_run_sends_nothing_again(site):
	module.send_order("SO-1", [])
	module.send_order("SO-1", [])
	assert len(site.sent) == 1
	assert list(site.requests) == ["PREQ-00001"]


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
	assert site.requests == {}


def test_with_no_send_function_no_request_is_made(site):
	site.functions["hub_erp_partner_send"] = []
	module.send_order("SO-1", [])
	assert site.requests == {}


def test_a_function_for_another_partner_leaves_the_request_to_the_next(site):
	calls = []
	site.functions["hub_erp_partner_send"].insert(
		0, lambda _request, _order, point: calls.append(point.partner)
	)
	module.send_order("SO-1", [])
	assert calls == ["Acme 3PL"]
	assert site.request("PREQ-00001").status == "Sent"


def test_a_refusal_is_kept_with_the_partners_reason_and_not_tried_again(site):
	site.send_answer = PartnerRefused("Unknown item WASHER")
	module.send_order("SO-1", [])
	request = site.request("PREQ-00001")
	assert (request.status, request.last_error, request.next_try_at) == (
		"Refused",
		"Unknown item WASHER",
		None,
	)
	assert site.comments == ["PREQ-00001: the partner said no: Unknown item WASHER"]


def test_a_failing_send_leaves_the_order_logs_the_error_and_tries_again_in_10_minutes(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	request = site.request("PREQ-00001")
	assert (request.status, request.tries, request.last_error) == ("Send failed", 1, "partner is down")
	assert request.next_try_at == datetime(2026, 11, 11, 9, 10)
	assert site.frappe.log_error.call_args.kwargs["reference_name"] == "SO-1"


def test_each_failed_try_waits_twice_as_long_and_the_sixth_is_the_last(site):
	# 10, 20, 40, 80 and 160 minutes after tries 1 to 5; none after the 6th.
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	waits = [site.request("PREQ-00001").next_try_at]
	for _try in range(5):
		module.run_request("PREQ-00001", [])
		waits.append(site.request("PREQ-00001").next_try_at)

	minutes = [int((when - NOW).total_seconds() // 60) if when else None for when in waits]
	assert minutes == [10, 20, 40, 80, 160, None]
	assert site.request("PREQ-00001").tries == 6


def test_a_request_no_function_takes_is_a_failure(site):
	site.send_answer = None
	module.send_order("SO-1", [])
	request = site.request("PREQ-00001")
	assert request.status == "Send failed"
	assert request.last_error == "No hub_erp_partner_send function took partner Acme 3PL."


# Send again.


def test_send_again_sends_a_failed_request_now_with_fresh_tries(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	assert module.send_again("PREQ-00001") == "PREQ-00001"
	assert site.request("PREQ-00001").status == "Queued"
	assert jobs(site, module.REQUEST_JOB) == [["PREQ-00001"]]

	module.run_request("PREQ-00001", [])
	assert (site.request("PREQ-00001").status, site.request("PREQ-00001").tries) == ("Sent", 1)
	assert len(site.sent) == 2


def test_a_sent_request_cannot_be_sent_again(site):
	module.send_order("SO-1", [])
	with pytest.raises(Thrown):
		module.send_again("PREQ-00001")


def test_send_again_on_a_cancelled_request_sends_its_lines_left_on_the_point_as_the_order_has_them_now(site):
	# Cancel at the partner, move line 3 away and lower line 4 from 2 to 1: line 4 alone goes, for 1.
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	site.lines[2]["fulfillment_point"] = "Other 3PL"
	site.lines[3].update(qty=1, stock_qty=1, stock_reserved_qty=1)

	assert module.send_again("PREQ-00001") == "PREQ-00002"
	module.run_request("PREQ-00002", [])
	assert site.sent[-1] == ("PREQ-00002", "SO-1", "Acme 3PL", ["SO-1-line-4"])
	assert [row.qty for row in site.request("PREQ-00002").lines] == [1]
	assert site.request("PREQ-00001").status == "Cancelled"

	module.send_order("SO-1", [])
	assert site.sent[-1] == ("PREQ-00003", "SO-1", "Beta 3PL", ["SO-1-line-3"])


def test_a_cancelled_request_whose_lines_all_left_is_not_sent_again(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.send_again("PREQ-00001")
	with pytest.raises(Thrown, match="No line"):
		module.send_again("PREQ-00001")


# An order On Hold, Closed or not submitted sends nothing.


def test_a_failed_send_waits_while_the_order_is_on_hold_and_goes_when_it_is_back(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	site.send_answer = True
	site.order["status"] = "On Hold"
	module.run_request("PREQ-00001", [])
	request = site.request("PREQ-00001")
	assert (request.status, request.tries, len(site.sent)) == ("Send failed", 1, 1)

	site.order["status"] = "To Deliver and Bill"
	module.run_request("PREQ-00001", [])
	assert (site.request("PREQ-00001").status, site.request("PREQ-00001").tries) == ("Sent", 2)


def test_send_again_is_refused_while_the_order_is_closed_or_not_submitted(site):
	site.send_answer = ConnectionError("partner is down")
	module.send_order("SO-1", [])
	for change in ({"status": "Closed"}, {"docstatus": 2, "status": "Cancelled"}):
		site.order.update(change)
		with pytest.raises(Thrown, match="nothing is sent"):
			module.send_again("PREQ-00001")


def test_a_cancel_still_goes_while_the_order_is_on_hold(site):
	module.send_order("SO-1", [])
	site.order["status"] = "On Hold"
	cancelled_at_partner(site, "PREQ-00001")
	assert site.request("PREQ-00001").status == "Cancelled"


# Cancel at partner, and the order's own cancel.


def test_cancel_at_partner_asks_the_partner_and_a_yes_cancels_the_request(site):
	module.send_order("SO-1", [])
	assert module.cancel_at_partner("PREQ-00001") == "Cancelling"
	module.run_request("PREQ-00001", [])
	assert site.cancelled == [("PREQ-00001", "Acme 3PL")]
	assert site.request("PREQ-00001").status == "Cancelled"


def test_a_partner_that_has_shipped_refuses_the_cancel(site):
	module.send_order("SO-1", [])
	site.cancel_answer = PartnerRefused("Already shipped")
	cancelled_at_partner(site, "PREQ-00001")
	request = site.request("PREQ-00001")
	assert (request.status, request.last_error) == ("Cancel refused", "Already shipped")


def test_a_failed_cancel_is_tried_again(site):
	module.send_order("SO-1", [])
	site.cancel_answer = TimeoutError("no answer")
	cancelled_at_partner(site, "PREQ-00001")
	request = site.request("PREQ-00001")
	assert (request.status, request.next_try_at) == ("Cancel failed", datetime(2026, 11, 11, 9, 10))


def test_a_request_the_partner_refused_is_cancelled_at_once_without_a_call(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	assert module.cancel_at_partner("PREQ-00001") == "Cancelled"
	assert site.cancelled == []


def test_an_order_whose_work_the_partner_holds_cannot_be_cancelled(site):
	# Captain: the partner decides first.
	module.send_order("SO-1", [])
	with pytest.raises(Thrown, match="Cancel at partner"):
		module.check_order_cancel(site.order)


def test_an_order_cancels_when_its_request_was_cancelled_at_the_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.check_order_cancel(site.order)


def test_an_order_cancel_cancels_a_request_the_partner_never_took(site):
	site.send_answer = PartnerRefused("Bad address")
	module.send_order("SO-1", [])
	module.check_order_cancel(site.order)
	assert site.request("PREQ-00001").status == "Cancelled"


# Lines the partner holds.


def edited(site, change):
	"""The order as a save sees it after `change` on its lines; the lines before are the doc before save."""
	before = Row(items=[Row(row) for row in site.lines])
	after = Row(items=[Row(row) for row in site.lines])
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


def test_a_line_cancelled_at_the_partner_moves_and_goes_to_its_new_partner(site):
	module.send_order("SO-1", [])
	cancelled_at_partner(site, "PREQ-00001")
	module.check_held_lines(edited(site, lambda items: items[2].update(fulfillment_point="Other 3PL")))

	site.lines[2]["fulfillment_point"] = "Other 3PL"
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
