# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import partner_send as module


class Row(dict):
	"""A record as Frappe gives it: a dict whose keys read as attributes too."""

	__getattr__ = dict.get


@pytest.fixture
def site():
	"""SO-1, submitted: a BOLT line on the Ship point "Ship queue" (Ready), a PIN line on the Pickup point "Counter"
	(Ready for pickup) and two lines on the Partner point "Partner ships" (With partner), none of them sent yet. The
	company app has one send function, which records each call."""
	order = Row(
		name="SO-1",
		docstatus=1,
		items=[
			Row(
				name="SO-1-line-1",
				item_code="BOLT",
				fulfillment_point="Ship queue",
				fulfillment_stage="Ready",
			),
			Row(
				name="SO-1-line-4",
				item_code="PIN",
				fulfillment_point="Counter",
				fulfillment_stage="Ready for pickup",
			),
			Row(
				name="SO-1-line-2",
				item_code="NUT",
				fulfillment_point="Partner ships",
				fulfillment_stage="With partner",
			),
			Row(
				name="SO-1-line-3",
				item_code="WASHER",
				fulfillment_point="Partner ships",
				fulfillment_stage="With partner",
			),
		],
	)
	points = {"Partner ships": Row(name="Partner ships", fulfillment_type="Partner", partner="Acme 3PL")}
	sent = []

	def send(sales_order, point, lines):
		sent.append((sales_order.name, point.name, point.partner, [row.name for row in lines]))

	state = {"order": order, "functions": [send], "sent": sent}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "hook_functions", side_effect=lambda _key: state["functions"]),
	):
		frappe.get_doc.side_effect = lambda doctype, name: {
			"Sales Order": lambda: state["order"],
			"Fulfillment Point": lambda: points[name],
		}[doctype]()

		def set_value(doctype, name, field, value, **_kwargs):
			# What the job stores on a line is what the next run reads.
			assert doctype == "Sales Order Item"
			next(row for row in order["items"] if row.name == name)[field] = value

		frappe.db.set_value.side_effect = set_value
		yield frappe, state


def test_a_partner_work_in_with_partner_is_sent_once_with_only_its_own_lines(site):
	_frappe, state = site
	module.send_order("SO-1", [])
	assert state["sent"] == [("SO-1", "Partner ships", "Acme 3PL", ["SO-1-line-2", "SO-1-line-3"])]


def test_a_work_already_sent_is_not_sent_again(site):
	# A re-save or a later stage refresh asks for the job again.
	_frappe, state = site
	module.send_order("SO-1", [])
	module.send_order("SO-1", [])
	assert len(state["sent"]) == 1


def test_a_partner_work_not_yet_with_the_partner_is_not_sent(site):
	_frappe, state = site
	for row in state["order"]["items"][2:]:
		row["fulfillment_stage"] = "Back ordered"
	module.send_order("SO-1", [])
	assert state["sent"] == []


def test_a_failing_function_leaves_the_work_sent_logs_the_error_and_the_next_function_still_runs(site):
	frappe, state = site

	def fails(_sales_order, _point, _lines):
		raise ConnectionError("partner is down")

	state["functions"].insert(0, fails)
	module.send_order("SO-1", [])
	assert [call[1] for call in state["sent"]] == ["Partner ships"]
	frappe.log_error.assert_called_once()
	assert frappe.log_error.call_args.kwargs["reference_name"] == "SO-1"
	module.send_order("SO-1", [])
	assert len(state["sent"]) == 1


def test_with_no_send_function_nothing_is_sent_or_marked(site):
	frappe, state = site
	state["functions"] = []
	module.send_order("SO-1", [])
	frappe.db.set_value.assert_not_called()
