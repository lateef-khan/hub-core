"""A company serves its intent router: the entry of agents.json whose module calls `intent_router`, loaded and served
by the AgentOS (app/company_agents.py) with its /intent route (hub_agno/intent/interface.py).

The made-up company's folder is acme/, its models models/, and its ERP the fake of fake_erp_methods.py. The run
note's claims are the ones the ERP and the hub program sign (agno-image/README.md). The expected score is the one
make_models.py gives a sentence whose key words are all one label's, of seven labels: 1 / (1 + 6 e^-10).
"""

import asyncio
import io
import json
import math
import shutil
import textwrap
import time
from collections.abc import Iterator
from typing import Any
from pathlib import Path

import httpx
import jwt
import pytest
from acme import CASE, FOLDER, MODELS, OWNER_PHONE
from agno.db.in_memory import InMemoryDb
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fake_erp_methods import FakeErpMethods

from app import agent_keys
from app.company_agents import CompanyAgents, build_agent_os, give_agent_keys, load
from app.run_note import keep_run_note

KEY = Ed25519PrivateKey.from_private_bytes(b"k" * 32)
PUBLIC_KEY = (
	KEY.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
)
NAME = "intent-router"
KEY_VARIABLE = "ERPNEXT_AGENT_AUTH_INTENT_ROUTER"
ERP_KEY = "token router-key:router-secret"
CASE_STATUS = "acme_custom.orders.case_status"
OWNER = {"channel": "voice", "audience": "customer", "phone": OWNER_PHONE}
ANSWER = {"found": True, "case": CASE["case"], "status": CASE["status"]}
TOP_SCORE = 1 / (1 + 6 * math.exp(-10))


def write_app(directory: Path, folder: Path = FOLDER) -> tuple[Path, Path]:
	"""Write agents.json with the router's entry, and the app's module that builds it. Return the list and the apps
	folder."""
	apps = directory / "apps"
	package = apps / "acme_custom" / "agents" / "intent_router"
	package.mkdir(parents=True)
	(apps / "acme_custom" / "__init__.py").touch()
	(apps / "acme_custom" / "agents" / "__init__.py").touch()
	(package / "__init__.py").write_text(
		textwrap.dedent(f"""
			from pathlib import Path

			from hub_agno.intent import intent_router

			WORKFLOW = intent_router("{NAME}", Path("{folder}"), models=Path("{MODELS}"))
		""")
	)
	entry = {
		"app": "acme_custom",
		"name": NAME,
		"module": "acme_custom.agents.intent_router",
		"kind": "workflow",
	}
	manifest = directory / "agents.json"
	manifest.write_text(json.dumps([entry]))

	return manifest, apps


def note(scopes: list[str]) -> str:
	claims = {"sub": "phone:call-9", "aud": "hub-agno", "scopes": scopes, "exp": int(time.time()) + 300}

	return jwt.encode(claims, KEY, algorithm="EdDSA")


@pytest.fixture
def erp(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeErpMethods]:
	fake = FakeErpMethods({CASE_STATUS: ANSWER})

	with fake.serve() as url:
		monkeypatch.setenv("ERP_MCP_URL", url)
		yield fake


@pytest.fixture
def written(tmp_path: Path) -> tuple[Path, Path]:
	return write_app(tmp_path)


@pytest.fixture
def company(written: tuple[Path, Path], erp: FakeErpMethods) -> CompanyAgents:
	company = load(*written)
	give_agent_keys(company, {KEY_VARIABLE: ERP_KEY})

	return company


def post(company: CompanyAgents, *requests: tuple[str, dict[str, Any]]) -> list[httpx.Response]:
	"""Post each (path, request) to the served AgentOS in turn, on one event loop, as uvicorn serves the image's
	app: what one request starts, the next can reuse."""
	app = keep_run_note(build_agent_os(company, db=InMemoryDb(), verification_keys=[PUBLIC_KEY]).get_app())

	async def send() -> list[httpx.Response]:
		transport = httpx.ASGITransport(app=app)

		async with httpx.AsyncClient(transport=transport, base_url="http://agno") as client:
			return [await client.post(path, **request) for path, request in requests]

	return asyncio.run(send())


def signed(scopes: list[str]) -> dict[str, str]:
	return {"Authorization": f"Bearer {note(scopes)}"}


def test_the_router_is_the_entrys_workflow_and_needs_the_entrys_key(
	written: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.setattr(agent_keys, "MANIFEST", written[0])
	monkeypatch.setattr(agent_keys, "APPS_DIR", written[1])
	lines = io.StringIO()

	agent_keys.main([], lines)

	assert [workflow.id for workflow in load(*written).workflows] == [NAME]
	assert lines.getvalue() == f"{NAME} {KEY_VARIABLE}\n"


def test_the_agentos_gives_the_router_its_database(company: CompanyAgents) -> None:
	db = InMemoryDb()

	build_agent_os(company, db=db, verification_keys=[PUBLIC_KEY])

	assert company.workflows[0].db is db


@pytest.mark.parametrize(
	("scopes", "status"),
	[
		(None, 401),
		(["agents:run"], 403),
		(["workflows:other-flow:run"], 403),
		([f"workflows:{NAME}:run"], 200),
		(["workflows:run"], 200),
	],
)
def test_intent_takes_only_a_note_that_may_run_the_router(
	company: CompanyAgents, scopes: list[str] | None, status: int
) -> None:
	headers = signed(scopes) if scopes is not None else {}

	(answer,) = post(
		company,
		(f"/workflows/{NAME}/intent", {"json": {"session_id": "c1", "text": "hello"}, "headers": headers}),
	)

	assert answer.status_code == status


def test_a_lookup_that_intent_starts_is_the_one_the_run_answers_with(
	company: CompanyAgents, erp: FakeErpMethods
) -> None:
	run_note = note([f"workflows:{NAME}:run"])
	headers = {"Authorization": f"Bearer {run_note}"}
	text = "where is my case 100200-1"
	run = {
		"message": text,
		"stream": "false",
		"session_id": "call-9",
		"session_state": json.dumps({"caller": OWNER}),
	}

	started, run = post(
		company,
		(
			f"/workflows/{NAME}/intent",
			{"json": {"session_id": "call-9", "text": text, "caller": OWNER}, "headers": headers},
		),
		(f"/workflows/{NAME}/runs", {"data": run, "headers": headers}),
	)

	assert started.json() == {
		"intent": "order_status",
		"score": pytest.approx(TOP_SCORE),
		"slots": {"order_no": CASE["case"]},
		"prefetching": True,
	}
	assert run.status_code == 200
	assert run.json()["content"]["text"] == f"Your case {CASE['case']} is {CASE['status']}."
	assert run.json()["content"]["prefetched"] is True
	assert erp.calls == [(CASE_STATUS, {"number": CASE["case"], "phone": OWNER_PHONE, "last_name": None})]
	assert set(erp.headers) == {(ERP_KEY, run_note)}


@pytest.mark.parametrize(
	"body",
	[
		{"session_id": "c1", "text": "where is my case", "caller": {"phone": OWNER_PHONE, "name": "Mallory"}},
		{"session_id": "c1", "text": "case " * 801},
		{"session_id": "", "text": "where is my case"},
		{"text": "where is my case"},
	],
	ids=[
		"a caller field the channel does not send",
		"over 4,000 characters",
		"an empty session",
		"no session",
	],
)
def test_a_bad_body_is_refused_before_any_lookup(
	company: CompanyAgents, erp: FakeErpMethods, body: dict
) -> None:
	(answer,) = post(
		company, (f"/workflows/{NAME}/intent", {"json": body, "headers": signed(["workflows:run"])})
	)

	assert answer.status_code == 422
	assert erp.calls == []


def test_a_folder_that_fails_its_check_stops_the_load_and_names_each_problem(tmp_path: Path) -> None:
	folder = tmp_path / "acme"
	shutil.copytree(FOLDER, folder)
	(folder / "templates" / "parts.j2").unlink()
	(folder / "templates" / "invoice.j2").unlink()

	with pytest.raises(SystemExit) as stop:
		load(*write_app(tmp_path / "company", folder=folder))

	assert str(stop.value).startswith(f"The intent router '{NAME}' ({folder}) does not pass its check:\n- ")
	assert "intent 'parts' has no template parts.j2" in str(stop.value)
	assert "intent 'invoice' has no template invoice.j2" in str(stop.value)
