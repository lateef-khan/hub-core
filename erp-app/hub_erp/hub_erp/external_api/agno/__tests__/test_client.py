# License: MIT
"""The Agno client against a real AgentOS of Agno 3.3.0 (lab_agent_os.py). What each run should give is what the plan's
lab found on the same Agno version: a failed step that Agno's defaults skip ends COMPLETED, a cancel at the time limit,
a pause for a yes, and a second call in one process that broke Agno's shared connection pool."""

import json
import time
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import BaseModel

from hub_erp.ai_agents import run_note
from hub_erp.external_api.agno import client
from hub_erp.external_api.agno.__tests__.lab_agent_os import ANSWER, SLOW_SECONDS, LabAgentOS, free_port
from hub_erp.external_api.agno.__tests__.lab_agent_os import KEY as LAB_KEY
from hub_erp.external_api.agno.client import AgnoAgent, AgnoChats, AgnoWorkflow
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


def keep_sessions(monkeypatch) -> list[str]:
	sessions = []
	real_run = AgnoWorkflow._run

	def run_and_keep_session(self, start, cancel):
		return real_run(self, lambda session_id: sessions.append(session_id) or start(session_id), cancel)

	monkeypatch.setattr(AgnoWorkflow, "_run", run_and_keep_session)
	return sessions


def assert_gone(flow: AgnoWorkflow, session_id: str) -> None:
	with pytest.raises(AgnoError, match="HTTP 404"):
		client._call(lambda: flow.client.get_session(session_id, headers=flow.headers))


def test_a_run_past_the_time_limit_is_cancelled_fails_the_call_and_is_gone_after_its_step_ends(
	lab, monkeypatch
):
	sessions = keep_sessions(monkeypatch)
	flow = workflow(lab, "slow", answer_seconds=1)

	with pytest.raises(AgnoError, match="no answer from Agno in 1 s"):
		flow.run("{}")

	time.sleep(SLOW_SECONDS)

	assert_gone(flow, sessions[0])


def test_a_run_that_stays_running_after_the_cancel_is_deleted_at_the_end_of_the_wait(lab, monkeypatch):
	monkeypatch.setattr(client, "CANCEL_SECONDS", 0.5)
	monkeypatch.setattr(
		AgnoWorkflow, "_get_run", lambda self, session_id, run_id: SimpleNamespace(status="RUNNING")
	)
	sessions = keep_sessions(monkeypatch)
	flow = workflow(lab, "echo", answer_seconds=0.5)
	started = time.monotonic()

	with pytest.raises(AgnoError, match="no answer from Agno in 0.5 s"):
		flow.run("{}")

	assert time.monotonic() - started < 3
	assert_gone(flow, sessions[0])


def test_a_run_that_waits_for_a_persons_yes_fails_the_call(lab):
	with pytest.raises(AgnoError, match="waits for a person's yes"):
		workflow(lab, "waits").run("{}")


def test_the_run_is_gone_from_agno_after_the_answer(lab, monkeypatch):
	sessions = keep_sessions(monkeypatch)
	flow = workflow(lab, "echo")
	flow.run("{}")

	assert_gone(flow, sessions[0])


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


AGNO_TIME_STEP_SECONDS = 1.1


PAGE = {"The page the person has open": {"doctype": "Sales Order", "name": "SO-1001"}}


def chat_as(lab: LabAgentOS, person: str, question: str, page: dict | None = None) -> str:
	"""Ask `helper` as `person`, with the page they have open if any, as the Ask AI chat does, and return the chat's
	thread."""
	thread = f"thread-{person}-{time.monotonic_ns()}"
	note = run_note.make_note(
		LAB_KEY, person=person, agent="helper", thread=thread, now=time.time(), scopes=["agents:helper:run"]
	)
	runs = client.AgentOSClient(lab.url, timeout=30)
	client._call(
		lambda: runs.run_agent(
			"helper",
			question,
			session_id=thread,
			headers={"Authorization": f"Bearer {note}"},
			dependencies=page,
			add_dependencies_to_context=page is not None,
		)
	)
	return thread


def chats_of(lab: LabAgentOS, person: str, agent: str = "helper") -> AgnoChats:
	note = run_note.make_note(
		LAB_KEY, person=person, agent=agent, thread=None, now=time.time(), scopes=AgnoChats.SCOPES
	)
	return AgnoChats(lab.url, note, agent, person)


def test_a_persons_old_chats_are_their_own_chats_with_that_agent(lab):
	first = chat_as(lab, "alice@example.com", "Where is order 1001?")
	time.sleep(AGNO_TIME_STEP_SECONDS)
	second = chat_as(lab, "alice@example.com", "And order 1002?")
	chat_as(lab, "bob@example.com", "Where is order 1003?")

	chats = chats_of(lab, "alice@example.com").list(limit=10)

	assert [chat.id for chat in chats] == [second, first]
	assert [chat.title for chat in chats] == ["And order 1002?", "Where is order 1001?"]


def test_a_person_has_no_old_chats_with_an_agent_they_never_asked(lab):
	chat_as(lab, "carol@example.com", "Where is order 1001?")

	assert chats_of(lab, "carol@example.com", agent="writer").list(limit=10) == []


def test_an_old_chat_shows_the_persons_questions_as_typed_and_the_agents_answers(lab):
	thread = chat_as(lab, "dave@example.com", "Where is order 1001?", PAGE)

	messages = chats_of(lab, "dave@example.com").messages(thread)

	assert [(message.role, message.content) for message in messages] == [
		("user", "Where is order 1001?"),
		("assistant", json.dumps(ANSWER)),
	]
	assert len({message.id for message in messages}) == 2


def test_another_persons_chat_cannot_be_opened(lab):
	thread = chat_as(lab, "erin@example.com", "Where is order 1001?")

	with pytest.raises(AgnoError):
		chats_of(lab, "frank@example.com").messages(thread)
