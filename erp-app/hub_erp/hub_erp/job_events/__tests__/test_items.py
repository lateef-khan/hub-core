# License: MIT

import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from hub_erp.job_events import items, job_item, privacy
from hub_erp.job_events.convert import convert


class Refused(Exception):
	pass


@pytest.fixture
def monitor(monkeypatch, tmp_path):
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
		log=tmp_path / "monitor.json.log",
		locks=[],
	)
	hooked = {"acme_custom.mail.draft_reply": ["acme.outcome", "gen_ai.request.model"]}
	frappe = SimpleNamespace(
		local=SimpleNamespace(
			job={"method": "acme_custom.mail.run"}, monitor=SimpleNamespace(data=state.line)
		),
		conf={"monitor": 1},
		get_hooks=lambda key: hooked if key == "hub_erp_job_span_attributes" else [],
	)

	def filelock(name, **options):
		state.locks.append((name, options))
		return nullcontext()

	monkeypatch.setattr(items, "frappe", frappe)
	monkeypatch.setattr(privacy, "frappe", frappe)
	monkeypatch.setattr(items, "get_trace_id", lambda: state.line["uuid"] if state.on else None)
	monkeypatch.setattr(
		items, "add_data_to_monitor", lambda **data: state.line.update(data) if state.on else None
	)
	monkeypatch.setattr(items, "filelock", filelock)
	monkeypatch.setattr(items, "log_file", lambda: str(state.log))
	monkeypatch.setattr(items, "_json_default", str)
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


def test_past_the_cap_items_are_not_recorded_and_the_cap_is_logged_once(monitor, monkeypatch, caplog):
	monkeypatch.setattr(items, "MAX_ITEMS", 2)

	for _ in range(5):
		with job_item("acme_custom.mail.draft_reply"):
			pass

	assert len(_recorded(monitor)) == 2
	assert set(monitor.line) == {
		"transaction_type",
		"uuid",
		"site",
		"timestamp",
		"duration",
		"job",
		"hub_core_items",
	}
	assert [r.levelname for r in caplog.records if r.name == items.__name__] == ["WARNING"]


def test_after_the_job_only_its_own_line_is_appended_to_the_monitor_log_under_the_monitors_lock(monitor):
	monitor.log.write_text('{"transaction_type":"request"}\n')
	with job_item("acme_custom.mail.draft_reply"):
		pass

	items.flush_now(method="acme_custom.mail.run", result=None)

	earlier, written = monitor.log.read_text().splitlines()
	assert earlier == '{"transaction_type":"request"}'
	assert json.loads(written) == json.loads(json.dumps(monitor.line))
	assert monitor.locks == [("monitor_flush", {"is_global": True, "timeout": 5})]
	(request,) = convert([earlier, written, written], {"service.name": "hub-erp"})
	(run, item) = request["resourceSpans"][0]["scopeSpans"][0]["spans"]
	assert run["status"] == {}
	assert item["status"] == {"code": 1}


def test_with_no_monitor_on_the_job_nothing_is_written(monitor):
	monitor.frappe.local.monitor = None

	items.flush_now()

	assert not monitor.log.exists()


def test_a_flush_that_fails_does_not_reach_the_job(monitor, monkeypatch):
	def fail(*_args, **_kwargs):
		raise TimeoutError("lock")

	monkeypatch.setattr(items, "filelock", fail)

	items.flush_now()

	assert not monitor.log.exists()
