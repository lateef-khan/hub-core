"""An ERP background job's AI calls: the switch that picks Open WebUI or Agno per job from AI Job Settings, and the
job's call to an Agno workflow or agent by its id, against a real AgentOS (docs/agno/erp-jobs.md)."""

import json
from types import SimpleNamespace
from unittest import mock

import jwt
import pytest

from hub_erp.ai_agents import run_note
from hub_erp.ai_agents.types.run_note_error import RunNoteError
from hub_erp.ai_jobs import agno_runs, switch
from hub_erp.ai_jobs.types.ai_job_error import AiJobError
from hub_erp.external_api.agno import client
from hub_erp.external_api.agno.__tests__.lab_agent_os import ANSWER, KEY, LabAgentOS

JOB = "acme_custom.jobs.mail.run"


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
	agent_os = LabAgentOS(tmp_path_factory.mktemp("agno"))
	yield agent_os
	agent_os.close()


@pytest.fixture
def site(monkeypatch):
	"""The site as a job reads it: the job that runs now (none yet), the rows of AI Job Settings and the site config."""
	site = SimpleNamespace(rows=[], frappe=mock.MagicMock())
	site.frappe.local = SimpleNamespace()
	site.frappe.conf = {}
	site.frappe.get_cached_doc = lambda doctype: SimpleNamespace(ai_jobs=site.rows)

	for module in (switch, agno_runs, run_note):
		monkeypatch.setattr(module, "frappe", site.frappe)

	monkeypatch.setattr(run_note, "site_key", lambda: KEY)
	monkeypatch.setattr(client, "POLL_SECONDS", 0.2)
	return site


def in_job(site, url: str = "") -> None:
	site.frappe.local.job = SimpleNamespace(method=JOB)
	site.frappe.conf["hub_agno_url"] = url


def test_the_switch_follows_the_running_jobs_row(site):
	in_job(site)
	row = SimpleNamespace(job=JOB, service="Agno")
	site.rows = [SimpleNamespace(job="acme_custom.jobs.other.run", service="Open WebUI"), row]

	assert switch.uses_agno() is True

	row.service = "Open WebUI"

	assert switch.uses_agno() is False


def test_a_job_the_scheduler_starts_is_named_by_its_own_method_in_the_switch_and_the_note(site):
	site.frappe.local.job = SimpleNamespace(
		method="frappe.core.doctype.scheduled_job_type.scheduled_job_type.run_scheduled_job",
		kwargs={"job_type": JOB, "job_id": "site::scheduled_job::mail.run", "scheduled_job_type": "mail.run"},
	)
	site.frappe.db.get_value = lambda doctype, name, field: (
		JOB if (doctype, name, field) == ("Scheduled Job Type", "mail.run", "method") else None
	)
	site.rows = [SimpleNamespace(job=JOB, service="Agno")]
	note = run_note.make_running_job_note("helper", ["workflows:echo:run"], 60)

	assert switch.uses_agno() is True
	assert jwt.decode(note, options={"verify_signature": False})["sub"] == f"job:{JOB}"


def test_a_job_with_no_row_is_an_error_that_names_the_job(site):
	in_job(site)

	with pytest.raises(AiJobError, match=JOB):
		switch.uses_agno()


def test_the_switch_works_only_inside_a_background_job(site):
	with pytest.raises(AiJobError):
		switch.uses_agno()


def test_a_job_runs_an_agno_workflow_by_its_id_signed_in_as_the_job_and_the_agent(site, lab, monkeypatch):
	in_job(site, lab.url)
	notes = []
	monkeypatch.setattr(
		agno_runs,
		"make_running_job_note",
		lambda *args: notes.append(run_note.make_running_job_note(*args)) or notes[-1],
	)

	reply = agno_runs.run_job_workflow("echo", '{"order": "1001"}', agent="helper")

	assert reply.data == {"you_sent": {"order": "1001"}}
	claims = jwt.decode(notes[0], options={"verify_signature": False})
	assert (claims["sub"], claims["act"]) == (f"job:{JOB}", {"sub": "helper"})


def test_a_job_asks_an_agno_agent_by_its_id(site, lab):
	in_job(site, lab.url)

	reply = agno_runs.ask_job_agent("helper", "Where is order 1001?")

	assert (json.loads(reply.text), reply.tools) == (ANSWER, ["order_status"])


def test_a_call_outside_a_background_job_is_refused_before_it_reaches_agno(site, lab):
	site.frappe.conf["hub_agno_url"] = lab.url

	with pytest.raises(RunNoteError):
		agno_runs.run_job_workflow("echo", "{}", agent="helper")


def test_a_site_with_no_agno_address_is_an_error_that_names_the_setting(site):
	in_job(site)

	with pytest.raises(AiJobError, match="hub_agno_url"):
		agno_runs.run_job_workflow("echo", "{}", agent="helper")
