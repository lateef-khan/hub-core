# License: MIT
"""The Agno client against a real AgentOS of Agno 3.3.0 (lab_agent_os.py). What each run should give is what the plan's
lab found on the same Agno version: a failed step that Agno's defaults skip ends COMPLETED, a cancel at the time limit,
a pause for a yes, and a second call in one process that broke Agno's shared connection pool."""

import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel

from hub_erp.external_api.agno import client
from hub_erp.external_api.agno.__tests__.lab_agent_os import ANSWER, LabAgentOS, free_port
from hub_erp.external_api.agno.client import AgnoAgent, AgnoWorkflow
from hub_erp.external_api.agno.types.agno_error import AgnoError
from hub_erp.external_api.types.external_api_error import ExternalApiError


class OrderAnswer(BaseModel):
	order: str
	status: str


class Order(BaseModel):
	order: str


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
	agent_os = LabAgentOS(tmp_path_factory.mktemp("agno"))
	yield agent_os
	agent_os.close()


@pytest.fixture(autouse=True)
def quick_poll(monkeypatch):
	monkeypatch.setattr(client, "POLL_SECONDS", 0.2)


def workflow(lab: LabAgentOS, workflow_id: str, **times) -> AgnoWorkflow:
	return AgnoWorkflow(lab.url, lab.note("helper", AgnoWorkflow.scopes(workflow_id)), workflow_id, **times)


def test_an_agent_answers_in_the_asked_shape_with_the_tools_it_called(lab):
	agent = AgnoAgent(lab.url, lab.note("helper", AgnoAgent.scopes("helper")), "helper")

	reply = agent.ask("Where is order 1001?", output_schema=OrderAnswer)

	assert reply.data == ANSWER
	assert json.loads(reply.text) == ANSWER
	assert reply.tools == ["order_status"]
	assert reply.run_id


def test_a_workflow_answers_its_last_steps_content(lab):
	reply = workflow(lab, "echo").run(Order(order="1001"))

	assert reply.data == {"you_sent": {"order": "1001"}}


def test_two_calls_in_one_process_both_answer(lab):
	first = workflow(lab, "echo").run('{"order": "1"}')
	second = workflow(lab, "echo").run('{"order": "2"}')

	assert (first.data, second.data) == ({"you_sent": {"order": "1"}}, {"you_sent": {"order": "2"}})


def test_a_step_agno_skipped_after_its_error_fails_the_call_though_the_run_completed(lab):
	with pytest.raises(AgnoError, match="the step send failed: the mail server said no"):
		workflow(lab, "skipped").run("{}")


def test_a_failed_run_fails_the_call_with_its_reason(lab):
	with pytest.raises(AgnoError, match="the run failed: .*the mail server said no"):
		workflow(lab, "fails").run("{}")


def test_a_run_past_the_time_limit_is_cancelled_and_fails_the_call(lab):
	with pytest.raises(AgnoError, match="no answer from Agno in 1 s"):
		workflow(lab, "slow", answer_seconds=1).run("{}")


def test_a_run_that_waits_for_a_persons_yes_fails_the_call(lab):
	with pytest.raises(AgnoError, match="waits for a person's yes"):
		workflow(lab, "waits").run("{}")


def test_the_run_is_gone_from_agno_after_the_answer(lab, monkeypatch):
	sessions = []
	real_run = AgnoWorkflow._run

	def run_and_keep_session(self, start, cancel):
		return real_run(self, lambda session_id: sessions.append(session_id) or start(session_id), cancel)

	monkeypatch.setattr(AgnoWorkflow, "_run", run_and_keep_session)
	flow = workflow(lab, "echo")
	flow.run("{}")

	with pytest.raises(AgnoError, match="HTTP 404"):
		flow._call(lambda: flow.client.get_session(sessions[0], headers=flow.headers))


def test_a_note_another_key_signed_is_refused(lab):
	note = lab.note(
		"helper", AgnoWorkflow.scopes("echo"), key=Ed25519PrivateKey.from_private_bytes(b"o" * 32)
	)

	with pytest.raises(AgnoError, match="HTTP 401 to POST /workflows/echo/runs"):
		AgnoWorkflow(lab.url, note, "echo").run("{}")


def test_a_note_for_another_workflow_is_refused(lab):
	with pytest.raises(AgnoError, match="HTTP 403"):
		AgnoWorkflow(lab.url, lab.note("helper", AgnoWorkflow.scopes("slow")), "echo").run("{}")


def test_an_unknown_workflow_is_named_by_its_status(lab):
	with pytest.raises(AgnoError, match="HTTP 404 to POST /workflows/nope/runs"):
		workflow(lab, "nope").run("{}")


def test_an_agentos_that_is_down_fails_the_call_as_an_outside_service_error():
	down = AgnoWorkflow(f"http://127.0.0.1:{free_port()}", "a-note", "echo", call_seconds=2)

	with pytest.raises(ExternalApiError, match="Agno could not be reached"):
		down.run("{}")
