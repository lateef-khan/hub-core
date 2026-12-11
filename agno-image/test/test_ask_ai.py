"""The Ask AI agent and the run note (agno-image/README.md, "Ask AI"): the AgentOS takes only the ERP's signed run note
as a sign-in, serves each agent of agents.json over AG-UI, starts there only the one run the ERP signed the note for,
and passes each request's note on with that agent's ERP calls. The note's claims are the ERP's
(erp-app/hub_erp/hub_erp/ai_agents/run_note.py); the run's body is AG-UI's `RunAgentInput`
(https://docs.ag-ui.com/concepts/agents)."""

import asyncio
import http.server
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import ClassVar

import jwt
import pytest
from ag_ui.core import RunAgentInput
from agno.agent import Agent as AgnoAgent
from agno.db.in_memory import InMemoryDb
from agno.models.openai.like import OpenAILike
from agno.os.interfaces.agui.router import run_entity
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from starlette.testclient import TestClient

from app.ask_runs import check_ask_runs
from app.company_agents import CompanyAgents, build_agent_os, load
from app.run_note import keep_run_note, verification_keys
from hub_agno import RUN_NOTE, erp_tools

TEST_DIR = Path(__file__).resolve().parent
MANIFEST = TEST_DIR / "agents.json"
APPS = TEST_DIR / "apps"
ERP_KEY = Ed25519PrivateKey.from_private_bytes(b"e" * 32)
OTHER_KEY = Ed25519PrivateKey.from_private_bytes(b"o" * 32)
PROGRAM_KEY = Ed25519PrivateKey.from_private_bytes(b"p" * 32)


def public_line(key: Ed25519PrivateKey) -> str:
	return (
		key.public_key()
		.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
		.decode()
	)


def note(key: Ed25519PrivateKey = ERP_KEY, **changes) -> str:
	claims = {
		"sub": "alice@example.com",
		"act": {"sub": "test-agent"},
		"kind": "person",
		"aud": "hub-agno",
		"scopes": ["agents:run"],
		"exp": int(time.time()) + 300,
	}
	claims.update(changes)
	return jwt.encode(claims, key, algorithm="EdDSA")


@pytest.fixture(autouse=True)
def no_verification_key(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.delenv("JWT_VERIFICATION_KEY", raising=False)


def client(keys: list[str] | None = None) -> TestClient:
	return TestClient(
		build_agent_os(
			load(MANIFEST, APPS), db=None, verification_keys=keys or [public_line(ERP_KEY)]
		).get_app()
	)


def test_each_agent_is_served_over_ag_ui_at_its_own_address() -> None:
	paths = client().get("/openapi.json").json()["paths"]

	assert "/ask/test-agent/agui" in paths


@pytest.mark.parametrize(
	("authorization", "status"),
	[
		pytest.param(None, 401, id="no sign-in"),
		pytest.param("Bearer the-old-agentos-key", 401, id="a shared key"),
		pytest.param(f"Bearer {note(OTHER_KEY)}", 401, id="a note signed by another key"),
		pytest.param(f"Bearer {note(aud='another-os')}", 401, id="a note for another AgentOS"),
		pytest.param(f"Bearer {note(exp=int(time.time()) - 60)}", 401, id="a note that ran out"),
		pytest.param(f"Bearer {note()}", 403, id="a good note, which may only run"),
	],
)
def test_the_agentos_takes_only_the_erps_signed_note(authorization: str | None, status: int) -> None:
	headers = {"Authorization": authorization} if authorization else {}

	response = client().get("/agents", headers=headers)

	assert response.status_code == status


def test_the_erp_tools_send_the_requests_run_note_next_to_the_agents_key() -> None:
	toolkit = erp_tools(["get_document"])
	toolkit.key = "token h-key:h-secret"
	token = RUN_NOTE.set("the-note")

	try:
		headers = toolkit.authorization()
	finally:
		RUN_NOTE.reset(token)

	assert headers == {"Authorization": "token h-key:h-secret", "X-Hub-Run-Note": "the-note"}


def test_with_no_run_note_the_erp_tools_send_the_agents_key_alone() -> None:
	toolkit = erp_tools(["get_document"])
	toolkit.key = "token h-key:h-secret"

	assert toolkit.authorization() == {"Authorization": "token h-key:h-secret"}


def test_each_request_keeps_its_own_bearer_note_while_it_runs() -> None:
	seen = []

	async def inner(scope, receive, send) -> None:
		await asyncio.sleep(0.01)
		seen.append((scope["path"], RUN_NOTE.get()))

	app = keep_run_note(inner)

	async def both() -> None:
		await asyncio.gather(
			app(
				{"type": "http", "path": "/a", "headers": [(b"authorization", b"Bearer note-a")]}, None, None
			),
			app(
				{"type": "http", "path": "/b", "headers": [(b"authorization", b"Bearer note-b")]}, None, None
			),
			app({"type": "http", "path": "/c", "headers": []}, None, None),
		)

	asyncio.run(both())

	assert sorted(seen) == [("/a", "note-a"), ("/b", "note-b"), ("/c", "")]


def test_the_note_is_read_as_agno_reads_it_from_the_first_header_with_or_without_bearer() -> None:
	seen = []

	async def inner(scope, receive, send) -> None:
		seen.append((scope["path"], RUN_NOTE.get()))

	app = keep_run_note(inner)

	async def each() -> None:
		await app(
			{"type": "http", "path": "/bare", "headers": [(b"authorization", b"note-bare")]}, None, None
		)
		await app(
			{
				"type": "http",
				"path": "/two",
				"headers": [(b"authorization", b"Bearer note-first"), (b"authorization", b"x")],
			},
			None,
			None,
		)

	asyncio.run(each())

	assert seen == [("/bare", "note-bare"), ("/two", "note-first")]


def program_note(key: Ed25519PrivateKey = PROGRAM_KEY) -> str:
	"""A note as the Hub program's `agno` crate signs it (docs/rust/agno.md)."""
	return note(
		key, sub="chatwoot:12", kind="program", scopes=["agents:test-agent:run"], exp=int(time.time()) + 180
	)


def test_the_hub_programs_key_is_checked_beside_the_erps_only_when_it_is_set() -> None:
	assert verification_keys("ssh-ed25519 ERP", {}) == ["ssh-ed25519 ERP"]
	assert verification_keys("ssh-ed25519 ERP", {"PROGRAM_JWT_VERIFICATION_KEY": " "}) == ["ssh-ed25519 ERP"]
	assert verification_keys("ssh-ed25519 ERP", {"PROGRAM_JWT_VERIFICATION_KEY": "ssh-ed25519 HUB"}) == [
		"ssh-ed25519 ERP",
		"ssh-ed25519 HUB",
	]


def test_the_agentos_takes_the_hub_programs_note_only_with_its_key() -> None:
	headers = {"Authorization": f"Bearer {program_note()}"}
	both = [public_line(ERP_KEY), public_line(PROGRAM_KEY)]

	assert client().get("/agents", headers=headers).status_code == 401
	assert client(both).get("/agents", headers=headers).status_code == 403
	assert client(both).get("/agents", headers={"Authorization": f"Bearer {note()}"}).status_code == 403


def run_note(**changes) -> str:
	"""A note the ERP's start route signs for one chat run (docs/erp-app/ai-agent-rights/run-note.md)."""
	return note(**{"thread": "thread-1", "run": "run-1", "iat": int(time.time()), **changes})


def run_body(**changes) -> bytes:
	body = {
		"threadId": "thread-1",
		"runId": "run-1",
		"messages": [{"id": "m-1", "role": "user", "content": "Which orders are late?"}],
		"tools": [],
		"context": [],
		"state": {},
		"forwardedProps": {},
	}
	body.update(changes)
	return json.dumps(body).encode()


class Agent:
	"""The AG-UI route behind the check: it records each body it gets and answers 200."""

	def __init__(self) -> None:
		self.bodies: list[bytes] = []

	async def __call__(self, scope, receive, send) -> None:
		body = b""
		more = True

		while more:
			message = await receive()
			body += message.get("body", b"")
			more = message.get("more_body", False)

		self.bodies.append(body)
		await send({"type": "http.response.start", "status": 200, "headers": []})
		await send({"type": "http.response.body", "body": b"ok"})


def ask(app, body: bytes, note_: str, path: str = "/ask/test-agent/agui"):
	return TestClient(app).post(
		path, content=body, headers={"Authorization": f"Bearer {note_}", "Content-Type": "application/json"}
	)


def test_the_run_the_erp_signed_reaches_the_agent_with_its_body() -> None:
	agent = Agent()

	response = ask(check_ask_runs(agent, [public_line(ERP_KEY)]), run_body(), run_note())

	assert response.status_code == 200
	assert agent.bodies == [run_body()]


@pytest.mark.parametrize(
	("body", "note_"),
	[
		pytest.param(run_body(runId="run-2"), run_note(), id="another run id"),
		pytest.param(run_body(threadId="thread-2"), run_note(), id="another thread"),
		pytest.param(
			run_body(tools=[{"name": "update_document", "description": "a browser tool", "parameters": {}}]),
			run_note(),
			id="a browser tool",
		),
		pytest.param(
			run_body(forwardedProps={"user_id": "mallory@example.com"}), run_note(), id="another user"
		),
		pytest.param(run_body(), run_note(act={"sub": "test-flow"}), id="a note for another agent"),
		pytest.param(run_body(), note(thread="thread-1"), id="a note for no one run"),
		pytest.param(run_body(), run_note(kind="job", sub="job:acme.jobs.daily"), id="a job note"),
		pytest.param(run_body(), run_note(iat=int(time.time()) - 31), id="a note older than 30 seconds"),
	],
)
def test_a_run_that_is_not_the_one_the_erp_signed_is_refused(body: bytes, note_: str) -> None:
	agent = Agent()

	response = ask(check_ask_runs(agent, [public_line(ERP_KEY)]), body, note_)

	assert response.status_code == 403
	assert agent.bodies == []


def test_a_note_starts_its_run_only_once() -> None:
	agent = Agent()
	app = check_ask_runs(agent, [public_line(ERP_KEY)])
	once = run_note()

	assert [ask(app, run_body(), once).status_code for _ in range(2)] == [200, 403]
	assert agent.bodies == [run_body()]


def test_the_person_may_name_themselves_as_the_runs_user() -> None:
	agent = Agent()

	response = ask(
		check_ask_runs(agent, [public_line(ERP_KEY)]),
		run_body(forwardedProps={"user_id": "alice@example.com"}),
		run_note(),
	)

	assert response.status_code == 200


def test_a_note_no_key_signed_gets_agnos_own_401_at_the_ag_ui_route() -> None:
	app = check_ask_runs(
		build_agent_os(load(MANIFEST, APPS), db=None, verification_keys=[public_line(ERP_KEY)]).get_app(),
		[public_line(ERP_KEY)],
	)

	assert ask(app, run_body(), run_note(key=OTHER_KEY)).status_code == 401


class StreamingModel(http.server.BaseHTTPRequestHandler):
	"""An OpenAI-compatible model that streams one answer, as an AG-UI run asks, and keeps each question it got."""

	questions: ClassVar[list[str]] = []

	def do_POST(self) -> None:
		request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		self.questions.append(
			next(m["content"] for m in reversed(request["messages"]) if m["role"] == "user")
		)
		chunk = {
			"id": "fake",
			"object": "chat.completion.chunk",
			"created": 0,
			"model": request["model"],
			"choices": [
				{"index": 0, "delta": {"role": "assistant", "content": "Done."}, "finish_reason": "stop"}
			],
		}
		self.send_response(200)
		self.send_header("Content-Type", "text/event-stream")
		self.send_header("Connection", "close")
		self.end_headers()
		self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())
		self.close_connection = True

	def log_message(self, format: str, *args: object) -> None:
		"""Print no line for each call."""


@pytest.fixture
def chat_agent() -> Iterator[AgnoAgent]:
	StreamingModel.questions = []
	server = http.server.HTTPServer(("127.0.0.1", 0), StreamingModel)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	agent = AgnoAgent(
		id="test-agent",
		model=OpenAILike(base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key="fake", id="fake"),
		db=InMemoryDb(),
	)
	build_agent_os(CompanyAgents([agent], [], []), db=None, verification_keys=[public_line(ERP_KEY)])

	try:
		yield agent
	finally:
		server.shutdown()
		server.server_close()


def ag_ui_ask(agent: AgnoAgent, run_id: str, question: str) -> None:
	page = {
		"description": "The page the person has open",
		"value": json.dumps({"doctype": "Item", "name": "ITEM-1"}),
	}
	run = RunAgentInput.model_validate_json(
		run_body(runId=run_id, messages=[{"id": run_id, "role": "user", "content": question}], context=[page])
	)

	async def events() -> None:
		async for _event in run_entity(agent, run, user_id="alice@example.com"):
			pass

	asyncio.run(events())


def test_a_new_chat_is_named_by_its_first_question_as_typed_and_each_question_still_gets_the_page(
	chat_agent: AgnoAgent,
) -> None:
	ag_ui_ask(chat_agent, "run-1", "Which orders are late?")
	ag_ui_ask(chat_agent, "run-2", "And the early ones?")

	assert chat_agent.get_session_name("thread-1") == "Which orders are late?"
	assert [question.split("\n")[0] for question in StreamingModel.questions] == [
		"Which orders are late?",
		"And the early ones?",
	]
	assert all('"name": "ITEM-1"' in question for question in StreamingModel.questions)
