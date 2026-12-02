# License: MIT

import json
from types import SimpleNamespace

import pytest

from hub_erp.job_events import items, job_item, privacy
from hub_erp.job_events.convert import convert


class Refused(Exception):
	pass


@pytest.fixture
def monitor(monkeypatch):
	"""A stand-in for the framework's monitor of one background job run: `line` is the data its `stop` dumps.
	The site's apps add the allow-list entries in `hooked`."""
	state = SimpleNamespace(
		line={
			"transaction_type": "job",
			"uuid": "5b1c3e0a-9f2d-4c6b-8a1e-2f3d4c5b6a7e",
			"site": "erp",
			"timestamp": "2026-12-02 22:00:00.000000",
			"duration": 1000,
			"job": {"method": "acme_custom.mail.run"},
		},
		on=True,
		flushed=0,
	)
	hooked = {"acme_custom.mail.draft_reply": ["acme.outcome", "gen_ai.request.model"]}
	frappe = SimpleNamespace(
		local=SimpleNamespace(job={"method": "acme_custom.mail.run"}),
		conf={"monitor": 1},
		get_hooks=lambda key: hooked if key == "hub_erp_job_span_attributes" else [],
	)

	def flush():
		state.flushed += 1

	monkeypatch.setattr(items, "frappe", frappe)
	monkeypatch.setattr(privacy, "frappe", frappe)
	monkeypatch.setattr(items, "get_trace_id", lambda: state.line["uuid"] if state.on else None)
	monkeypatch.setattr(
		items, "add_data_to_monitor", lambda **data: state.line.update(data) if state.on else None
	)
	monkeypatch.setattr(items, "flush", flush)
	state.frappe = frappe
	return state


def _recorded(monitor):
	return json.loads(json.dumps(monitor.line)).get("hub_core_items", [])


def test_an_item_that_ends_is_an_ok_item_with_its_allowed_attributes_in_the_jobs_monitor_line(monitor):
	with job_item("acme_custom.mail.draft_reply", {"acme.outcome": "drafted"}) as item:
		item.set_attribute("gen_ai.request.model", "a-model")

	(recorded,) = _recorded(monitor)
	assert recorded["name"] == "acme_custom.mail.draft_reply"
	assert recorded["status"] == "OK"
	assert recorded["end"] >= recorded["start"] > 0
	assert recorded["attributes"] == {"acme.outcome": "drafted", "gen_ai.request.model": "a-model"}


def test_an_item_that_raises_is_an_error_item_with_the_error_type_and_never_the_message(monitor):
	with pytest.raises(Refused), job_item("acme_custom.mail.draft_reply"):
		raise Refused("mail for someone@example.com")

	(recorded,) = _recorded(monitor)
	assert recorded["status"] == "ERROR"
	assert recorded["attributes"] == {"error.type": f"{__name__}.Refused"}
	assert "someone@example.com" not in json.dumps(monitor.line)


def test_the_items_done_before_a_crash_are_in_the_line_and_become_child_spans(monitor):
	with pytest.raises(KeyError):
		with job_item("acme_custom.mail.draft_reply", {"acme.outcome": "drafted"}):
			pass
		with job_item("acme_custom.mail.draft_reply"):
			raise KeyError("someone@example.com")
	# The framework then adds the job's error and dumps the line.
	monitor.line["exception"] = "KeyError"

	(request,) = convert([json.dumps(monitor.line)], {"service.name": "hub-erp"})
	run, done, failed = request["resourceSpans"][0]["scopeSpans"][0]["spans"]

	assert run["status"] == {"code": 2}
	assert done["parentSpanId"] == failed["parentSpanId"] == run["spanId"]
	assert (done["status"], failed["status"]) == ({"code": 1}, {"code": 2})
	assert "@" not in json.dumps(request)


def test_an_email_address_or_an_unlisted_key_is_dropped_and_a_long_text_is_cut(monitor):
	with job_item(
		"acme_custom.mail.draft_reply", {"acme.outcome": "x" * 300, "email.subject": "Order"}
	) as item:
		item.set_attributes(
			{"gen_ai.request.model": "someone@example.com", "acme.to": "Someone <someone@example.com>"}
		)

	(recorded,) = _recorded(monitor)
	assert recorded["attributes"] == {"acme.outcome": "x" * 128}
	assert "@" not in json.dumps(monitor.line)


def test_an_item_name_not_on_the_allow_list_is_not_recorded(monitor):
	with job_item("Reply to someone@example.com"):
		pass

	assert _recorded(monitor) == []


@pytest.mark.parametrize("where", ["monitor off", "not a background job"])
def test_with_the_monitor_off_or_outside_a_job_the_block_runs_and_nothing_is_recorded(monitor, where):
	if where == "monitor off":
		monitor.on = False
	else:
		monitor.frappe.local.job = None
	ran = []

	with job_item("acme_custom.mail.draft_reply") as item:
		item.set_attribute("acme.outcome", "drafted")
		ran.append(True)

	assert ran == [True]
	assert _recorded(monitor) == []


def test_past_the_cap_items_are_counted_not_recorded(monitor, monkeypatch):
	monkeypatch.setattr(items, "MAX_ITEMS", 2)

	for _ in range(5):
		with job_item("acme_custom.mail.draft_reply"):
			pass

	assert len(_recorded(monitor)) == 2
	assert monitor.line["hub_core_items_dropped"] == 3


def test_after_the_job_the_monitor_line_is_written_at_once(monitor):
	items.flush_now(method="acme_custom.mail.run", result=None)

	assert monitor.flushed == 1


def test_a_flush_that_fails_does_not_reach_the_job(monitor, monkeypatch):
	def fail():
		raise TimeoutError("lock")

	monkeypatch.setattr(items, "flush", fail)

	items.flush_now()
