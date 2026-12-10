# License: MIT
"""The ERP runs an agent of `hub_erp_agents` by its name on a real AgentOS (lab_agent_os.py), signed in with a job note
for that one agent, and keeps the outcome on its AI Agent record (docs/agno/erp-jobs.md)."""

import json
from types import SimpleNamespace
from unittest import mock

import jwt
import pytest

from hub_erp.ai_agents import run_checks, run_note, runs
from hub_erp.ai_agents.types.agent_run_error import AgentRunError
from hub_erp.ai_agents.types.run_note_error import RunNoteError
from hub_erp.external_api.agno import client
from hub_erp.external_api.agno.__tests__.lab_agent_os import KEY, LabAgentOS
from hub_erp.external_api.agno.types.agno_error import AgnoError

JOB = "acme_custom.jobs.mail.run"


class Record(dict):
	"""Stands in for the framework's `_dict` that `get_value(..., as_dict=True)` returns."""

	__getattr__ = dict.get


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
	agent_os = LabAgentOS(tmp_path_factory.mktemp("agno"))
	yield agent_os
	agent_os.close()


class Site:
	"""The AI Agent records, the site config and the job that runs now, in memory."""

	def __init__(self, url: str):
		self.records = {
			"echo": {
				"service": "Agno",
				"kind": "Workflow",
				"listed": 1,
				"enabled": 1,
				"runs_on": "Agno",
				"items": 0,
			},
			"helper": {
				"service": "Agno",
				"kind": "Agent",
				"listed": 1,
				"enabled": 1,
				"runs_on": "Agno",
				"items": 0,
			},
		}
		self.frappe = mock.MagicMock()
		self.frappe.local = SimpleNamespace(job=SimpleNamespace(method=JOB))
		self.frappe.conf = {"hub_agno_url": url}
		self.frappe.db.get_value.side_effect = self.get_value
		self.frappe.db.set_value.side_effect = lambda doctype, name, values, **_: self.records[name].update(
			values
		)
		self.notes = []

	def get_value(self, doctype, name, fields, as_dict=False):
		record = self.records.get(name)

		if record is None:
			return None

		return Record({field: record.get(field) for field in fields})


@pytest.fixture
def site(lab, monkeypatch):
	site = Site(lab.url)

	for module in (runs, run_checks, run_note):
		monkeypatch.setattr(module, "frappe", site.frappe)

	monkeypatch.setattr(run_checks, "_", lambda text: text)
	monkeypatch.setattr(run_note, "site_key", lambda: KEY)
	monkeypatch.setattr(client, "POLL_SECONDS", 0.2)
	make_note = run_note.make_running_job_note
	monkeypatch.setattr(
		runs, "make_running_job_note", lambda *args: site.notes.append(make_note(*args)) or site.notes[-1]
	)
	return site


def claims(note: str) -> dict:
	return jwt.decode(note, options={"verify_signature": False})


def test_a_job_runs_a_workflow_by_its_name_signed_in_for_that_one_workflow(site):
	reply = runs.call_agent("echo", '{"order": "1001"}')

	assert reply.data == {"you_sent": {"order": "1001"}}
	note = claims(site.notes[0])
	assert (note["sub"], note["act"]) == (f"job:{JOB}", {"sub": "echo"})
	assert note["scopes"] == ["workflows:echo:run", "sessions:read", "sessions:delete"]


def test_a_job_asks_an_agent_by_its_name(site):
	reply = runs.call_agent("helper", "Where is order 1001?")

	assert json.loads(reply.text) == {"order": "1001", "status": "shipped"}
	assert claims(site.notes[0])["scopes"] == ["agents:helper:run", "sessions:read", "sessions:delete"]


def test_the_record_keeps_the_last_run_its_outcome_and_agnos_run_id(site):
	reply = runs.call_agent("echo", "{}")

	record = site.records["echo"]
	assert (record["last_outcome"], record["last_error"], record["last_run_id"]) == (
		"Completed",
		"",
		reply.run_id,
	)
	assert record["last_run"]


def test_a_failed_run_is_kept_on_the_record_with_its_error(site):
	with pytest.raises(AgnoError):
		runs.call_agent("echo", "not json")

	record = site.records["echo"]
	assert record["last_outcome"] == "Failed"
	assert record["last_error"].startswith("the run failed")
	assert record["last_run_id"] == ""


@pytest.mark.parametrize(
	("change", "message"),
	[
		pytest.param({"enabled": 0}, "echo is turned off", id="turned off"),
		pytest.param({"runs_on": "Open WebUI"}, "echo runs on Open WebUI", id="runs on open webui"),
		pytest.param({"listed": 0}, "No app lists echo", id="no app lists it"),
		pytest.param({"service": "Open WebUI"}, "echo is an Open WebUI agent", id="an open webui agent"),
	],
)
def test_an_agent_the_erp_may_not_run_on_agno_is_refused_before_it_reaches_agno(site, change, message):
	site.records["echo"].update(change)

	with pytest.raises(AgentRunError, match=message):
		runs.call_agent("echo", "{}")

	assert site.notes == []


def test_an_agent_with_no_record_is_refused(site):
	with pytest.raises(AgentRunError, match="nope has no AI Agent record"):
		runs.call_agent("nope", "{}")


def test_a_site_with_no_agno_address_is_refused_with_the_setting(site):
	site.frappe.conf["hub_agno_url"] = ""

	with pytest.raises(AgentRunError, match="hub_agno_url"):
		runs.call_agent("echo", "{}")


def test_a_call_outside_a_background_job_is_refused(site, monkeypatch):
	site.frappe.local.job = None
	monkeypatch.setattr(runs, "make_running_job_note", run_note.make_running_job_note)

	with pytest.raises(RunNoteError):
		runs.call_agent("echo", "{}")


def test_a_scheduled_run_with_no_items_runs_the_agent_once_with_an_empty_input(site):
	runs.run_scheduled("echo")

	assert site.records["echo"]["last_outcome"] == "Completed"
	assert [claims(note)["scopes"][0] for note in site.notes] == ["workflows:echo:run"]


def test_a_scheduled_run_with_items_runs_the_agent_once_per_item_and_logs_a_failed_one(site):
	site.records["echo"]["items"] = 1

	runs.run_scheduled("echo")

	assert [claims(note)["scopes"][0] for note in site.notes] == [
		"workflows:echo-items:run",
		"workflows:echo:run",
		"workflows:echo:run",
		"workflows:echo:run",
	]
	assert site.frappe.log_error.call_count == 1
	assert site.records["echo"]["last_outcome"] == "Completed"


def test_a_scheduled_run_whose_items_run_fails_keeps_the_failure_and_runs_nothing_more(site):
	site.records["helper"].update(items=1)

	runs.run_scheduled("helper")

	assert site.records["helper"]["last_outcome"] == "Failed"
	assert "helper-items" in site.records["helper"]["last_error"]
	assert len(site.notes) == 1
	site.frappe.log_error.assert_called_once()


def test_a_scheduled_run_of_an_agent_turned_off_since_it_was_queued_runs_nothing(site):
	site.records["echo"]["enabled"] = 0

	runs.run_scheduled("echo")

	assert site.notes == []
	site.frappe.log_error.assert_called_once()
