"""The Ask AI agent and the run note (agno-image/README.md, "Ask AI"): the AgentOS takes only the ERP's signed run note
as a sign-in, serves each of the company's agents over AG-UI, and passes each request's note on with that agent's ERP
calls. The note's claims are the ERP's (erp-app/hub_erp/hub_erp/ai_agents/run_note.py)."""

import asyncio
import io
import textwrap
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from starlette.testclient import TestClient

from app import ask_ai
from app.company_agents import build_agent_os, load
from app.run_note import keep_run_note
from hub_agno import RUN_NOTE, erp_tools

ERP_KEY = Ed25519PrivateKey.from_private_bytes(b"e" * 32)
OTHER_KEY = Ed25519PrivateKey.from_private_bytes(b"o" * 32)


def public_line(key: Ed25519PrivateKey) -> str:
	return (
		key.public_key()
		.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
		.decode()
	)


def note(key: Ed25519PrivateKey = ERP_KEY, **changes) -> str:
	claims = {
		"sub": "alice@example.com",
		"act": {"sub": "helper"},
		"kind": "person",
		"aud": "hub-agno",
		"scopes": ["agents:run"],
		"exp": int(time.time()) + 300,
	}
	claims.update(changes)
	return jwt.encode(claims, key, algorithm="EdDSA")


@pytest.fixture(autouse=True)
def company_model_settings(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("MODEL_BASE_URL", "http://model.invalid/v1")
	monkeypatch.setenv("MODEL_API_KEY", "model-key")
	monkeypatch.setenv("MODEL_ID", "model")
	monkeypatch.delenv("JWT_VERIFICATION_KEY", raising=False)


def write_agents(directory: Path, init: str) -> Path:
	agents = directory / "agents"
	agents.mkdir()
	(agents / "__init__.py").write_text(init)
	return agents


HELPER = textwrap.dedent("""
	from agno.agent import Agent
	from hub_agno import company_model, erp_tools

	helper = Agent(id="helper", model=company_model(), tools=[erp_tools(["get_document"])])
	writer = Agent(id="writer", model=company_model())
	AGENTS = [helper, writer]
""")


def client(agents: Path) -> TestClient:
	return TestClient(
		build_agent_os(load(agents), db=None, verification_keys=[public_line(ERP_KEY)]).get_app()
	)


def test_each_agent_is_served_over_ag_ui_at_its_own_address(tmp_path: Path) -> None:
	paths = client(write_agents(tmp_path, HELPER)).get("/openapi.json").json()["paths"]

	assert {"/ask/helper/agui", "/ask/writer/agui"} <= set(paths)


def test_an_agent_whose_id_the_erp_cannot_name_gets_no_ag_ui_address(tmp_path: Path) -> None:
	agents = write_agents(tmp_path, HELPER + 'AGENTS.append(Agent(id="Big Helper", model=company_model()))\n')

	paths = client(agents).get("/openapi.json").json()["paths"]

	assert [path for path in paths if path.endswith("/agui")] == ["/ask/helper/agui", "/ask/writer/agui"]


def test_an_ask_ai_agent_that_is_not_in_agents_is_refused(tmp_path: Path) -> None:
	agents = write_agents(
		tmp_path, HELPER + 'from agno.agent import Agent\nASK_AI = Agent(id="stray", model=company_model())\n'
	)

	with pytest.raises(SystemExit, match="ASK_AI .* one of AGENTS"):
		load(agents)


def test_ask_ai_prints_the_agent_the_company_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setattr(ask_ai, "AGENTS_DIR", write_agents(tmp_path, HELPER + "ASK_AI = helper\n"))
	out = io.StringIO()

	ask_ai.main(out)

	assert out.getvalue() == "helper\n"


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
def test_the_agentos_takes_only_the_erps_signed_note(
	tmp_path: Path, authorization: str | None, status: int
) -> None:
	headers = {"Authorization": authorization} if authorization else {}

	response = client(write_agents(tmp_path, HELPER + "ASK_AI = helper\n")).get("/agents", headers=headers)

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
