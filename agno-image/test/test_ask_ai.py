"""The Ask AI agent and the run note (agno-image/README.md, "Ask AI"): the AgentOS takes only the ERP's signed run note
as a sign-in, serves each agent of agents.json over AG-UI, and passes each request's note on with that agent's ERP
calls. The note's claims are the ERP's (erp-app/hub_erp/hub_erp/ai_agents/run_note.py)."""

import asyncio
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from starlette.testclient import TestClient

from app.company_agents import build_agent_os, load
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
def company_model_settings(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setenv("MODEL_BASE_URL", "http://model.invalid/v1")
	monkeypatch.setenv("MODEL_API_KEY", "model-key")
	monkeypatch.setenv("MODEL_ID", "model")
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
