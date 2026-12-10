"""The Ask AI route: a person signed in to the ERP asks an Agno agent that one of their roles may use, and the route,
not the browser, says who the person is and which run it is (docs/erp-app/ask-ai/agno.md). Agno is a fake here
(httpx's MockTransport); the old chats' reader against a real AgentOS is in external_api/agno/__tests__/."""

import functools
import json
from types import SimpleNamespace
from typing import ClassVar
from unittest import mock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_agents import run_checks, run_note
from hub_erp.ask_ai import api
from hub_erp.external_api.agno.client import AgnoChats
from hub_erp.external_api.agno.types.agno_error import AgnoError
from hub_erp.external_api.agno.types.chat_message import ChatMessage
from hub_erp.external_api.agno.types.old_chat import OldChat

KEY = Ed25519PrivateKey.from_private_bytes(b"k" * 32)
PERSON = "alice@example.com"
AGNO = "http://agno:7777"
BROWSER_RUN = {
	"threadId": "thread-1",
	"runId": "browser-run",
	"messages": [{"id": "m-1", "role": "user", "content": "Which orders are late?"}],
	"tools": [{"name": "update_document", "description": "a browser tool", "parameters": {}}],
	"context": [],
	"state": {},
	"forwardedProps": {"user_id": "mallory@example.com"},
}
AGNO_STREAM = (
	b'data: {"type":"RUN_STARTED","threadId":"thread-1","runId":"r"}\n\n'
	b'data: {"type":"RUN_FINISHED","threadId":"thread-1","runId":"r"}\n\n'
)


def record(title: str, *roles: str, **changes) -> dict:
	"""An AI Agent record the chat can talk to, with its Ask AI roles."""
	return {
		"title": title,
		"service": "Agno",
		"kind": "Agent",
		"enabled": 1,
		"listed": 1,
		"runs_on": "Agno",
		"roles": list(roles),
		**changes,
	}


HELPER = {"helper": record("Helper", "Sales User", "Accounts User")}


class Errors:
	PermissionError = type("PermissionError", (Exception,), {})
	ServiceUnavailableError = type("ServiceUnavailableError", (Exception,), {})
	ValidationError = type("ValidationError", (Exception,), {})


class Site:
	"""The signed-in user and their roles, the site's Agno settings, the AI Agent records with their Ask AI roles,
	the posted body and the agent it names, and a fake Agno that records what it got."""

	def __init__(
		self,
		monkeypatch,
		*,
		user=PERSON,
		user_type="System User",
		roles=("Sales User",),
		agents=None,
		conf=None,
		body=BROWSER_RUN,
		asked="helper",
		agno=None,
	):
		self.sent: list[httpx.Request] = []
		self.agno = agno or (lambda request: httpx.Response(200, stream=httpx.ByteStream(AGNO_STREAM)))
		agents = HELPER if agents is None else agents
		frappe = mock.MagicMock()
		monkeypatch.setattr(api, "frappe", frappe)
		monkeypatch.setattr(run_checks, "frappe", frappe)
		monkeypatch.setattr(run_checks, "_", lambda text: text)
		frappe.session = SimpleNamespace(user=user)
		frappe.get_cached_value = lambda doctype, name, field: user_type
		frappe.get_all = functools.partial(self.get_all, agents)
		frappe.get_roles = lambda person: [*roles, "All"] if person == user else []
		frappe.conf = conf if conf is not None else {"hub_agno_url": AGNO}
		frappe.request = SimpleNamespace(get_data=lambda: json.dumps(body).encode(), args={"agent": asked})
		for name in ("PermissionError", "ServiceUnavailableError", "ValidationError"):
			setattr(frappe, name, getattr(Errors, name))

		def throw(message, exc=Exception, **_kwargs):
			raise exc(message)

		frappe.throw = throw
		monkeypatch.setattr(run_note, "site_key", lambda: KEY)
		monkeypatch.setattr(
			api.httpx, "Client", functools.partial(httpx.Client, transport=httpx.MockTransport(self.answer))
		)

	@staticmethod
	def get_all(agents, doctype, filters=None, fields=None):
		if doctype == "AI Agent":
			return [SimpleNamespace(name=name, **values) for name, values in agents.items()]

		assert (doctype, filters) == ("Has Role", {"parenttype": "AI Agent", "parentfield": "ask_ai_roles"})
		return [
			SimpleNamespace(parent=name, role=role)
			for name, values in agents.items()
			for role in values["roles"]
		]

	def answer(self, request: httpx.Request) -> httpx.Response:
		self.sent.append(request)
		return self.agno(request)


def body_of(response) -> bytes:
	return b"".join(response.response)


def test_the_run_goes_to_the_agents_ag_ui_route_signed_with_a_note_for_the_person(monkeypatch):
	site = Site(monkeypatch)

	body_of(api.run())

	[request] = site.sent
	assert str(request.url) == "http://agno:7777/ask/helper/agui"
	scheme, note = request.headers["Authorization"].split(" ")
	claims = jwt.decode(note, KEY.public_key(), algorithms=["EdDSA"], audience="hub-agno")
	assert (scheme, claims["sub"], claims["act"], claims["thread"]) == (
		"Bearer",
		PERSON,
		{"sub": "helper"},
		"thread-1",
	)


def test_the_route_not_the_browser_sets_the_person_the_run_id_and_no_browser_tool(monkeypatch):
	site = Site(monkeypatch)

	body_of(api.run())

	sent = json.loads(site.sent[0].content)
	assert sent["forwardedProps"] == {"user_id": PERSON}
	assert sent["runId"] not in ("", "browser-run")
	assert sent["tools"] == []
	assert (sent["threadId"], sent["messages"]) == ("thread-1", BROWSER_RUN["messages"])


def test_the_page_the_person_has_open_reaches_agno_as_ag_uis_context(monkeypatch):
	page = [{"description": "The ERP page the person has open", "value": "Sales Order SO-0123"}]
	site = Site(monkeypatch, body={**BROWSER_RUN, "context": page})

	body_of(api.run())

	assert json.loads(site.sent[0].content)["context"] == page


def test_each_run_gets_its_own_run_id(monkeypatch):
	site = Site(monkeypatch)

	body_of(api.run())
	body_of(api.run())

	assert len({json.loads(request.content)["runId"] for request in site.sent}) == 2


def test_agnos_answer_streams_back_unbuffered(monkeypatch):
	Site(monkeypatch)

	response = api.run()

	assert response.mimetype == "text/event-stream"
	assert response.headers["X-Accel-Buffering"] == "no"
	assert body_of(response) == AGNO_STREAM


def test_the_run_goes_to_the_agent_the_chat_names(monkeypatch):
	agents = {**HELPER, "buyer": record("Buyer", "Sales User")}
	site = Site(monkeypatch, agents=agents, asked="buyer")

	body_of(api.run())

	assert str(site.sent[0].url) == "http://agno:7777/ask/buyer/agui"


@pytest.mark.parametrize(
	("user", "user_type"),
	[
		pytest.param("Guest", "Website User", id="signed out"),
		pytest.param("hub-ai-helper@erp.invalid", "System User", id="an AI agent's key"),
	],
)
def test_a_guest_or_an_agent_may_not_ask(monkeypatch, user, user_type):
	site = Site(monkeypatch, user=user, user_type=user_type, roles=("Sales User", "Guest"))

	with pytest.raises(Errors.PermissionError, match="only for people signed in"):
		api.run()

	assert site.sent == []


def test_a_person_with_one_of_the_ask_ai_roles_of_the_agents_record_may_ask(monkeypatch):
	site = Site(monkeypatch, roles=("Accounts User",))

	body_of(api.run())

	assert len(site.sent) == 1


def test_a_website_user_whose_role_an_admin_gave_the_agent_may_ask(monkeypatch):
	site = Site(
		monkeypatch,
		user="dealer@example.com",
		user_type="Website User",
		roles=("Customer",),
		agents={"helper": record("Helper", "Customer")},
	)

	body_of(api.run())

	assert json.loads(site.sent[0].content)["forwardedProps"] == {"user_id": "dealer@example.com"}


@pytest.mark.parametrize(
	("user_type", "roles", "agents", "asked"),
	[
		pytest.param("System User", ("Stock User",), None, "helper", id="none of its roles"),
		pytest.param("System User", ("Sales User",), {}, "helper", id="no record"),
		pytest.param("System User", ("Sales User",), None, "buyer", id="another agent"),
		pytest.param("System User", ("Sales User",), None, "", id="no agent named"),
		pytest.param("Website User", ("Customer",), None, "helper", id="a website user with no agent role"),
	],
)
def test_a_person_without_one_of_the_ask_ai_roles_of_the_agents_record_is_refused(
	monkeypatch, user_type, roles, agents, asked
):
	site = Site(monkeypatch, user_type=user_type, roles=roles, agents=agents, asked=asked)

	with pytest.raises(Errors.PermissionError, match=f"None of your roles may use the Ask AI agent {asked}"):
		api.run()

	assert site.sent == []


def test_a_site_without_the_agno_address_is_not_connected_and_calls_nothing(monkeypatch):
	site = Site(monkeypatch, conf={})

	with pytest.raises(Errors.ServiceUnavailableError, match="not connected"):
		api.run()

	assert site.sent == []
	assert api.connected() is False


def test_a_site_with_the_agno_address_is_connected(monkeypatch):
	Site(monkeypatch)

	assert api.connected() is True


def test_a_body_that_is_not_an_ag_ui_run_is_refused(monkeypatch):
	site = Site(monkeypatch, body={"messages": "hello"})

	with pytest.raises(Errors.ValidationError):
		api.run()

	assert site.sent == []


def test_a_run_agno_refuses_is_an_error_that_says_so(monkeypatch):
	Site(monkeypatch, agno=lambda request: httpx.Response(404, json={"detail": "Session not found"}))

	with pytest.raises(Errors.ServiceUnavailableError, match="404"):
		api.run()


def test_an_agno_that_does_not_answer_is_an_error(monkeypatch):
	def down(request):
		raise httpx.ConnectError("connection refused", request=request)

	Site(monkeypatch, agno=down)

	with pytest.raises(Errors.ServiceUnavailableError, match="could not reach"):
		api.run()


class BrokenStream(httpx.SyncByteStream):
	"""Agno's answer that starts, then goes quiet past the read limit."""

	def __iter__(self):
		yield AGNO_STREAM.split(b"\n\n")[0] + b"\n\n"
		raise httpx.ReadTimeout("no answer")


def test_an_answer_that_stops_ends_with_ag_uis_run_error(monkeypatch):
	Site(monkeypatch, agno=lambda request: httpx.Response(200, stream=BrokenStream()))

	events = [line for line in body_of(api.run()).decode().split("\n\n") if line]

	assert events[0].startswith('data: {"type":"RUN_STARTED"')
	assert json.loads(events[-1].removeprefix("data: "))["type"] == "RUN_ERROR"


def offered(site_agents) -> list[str]:
	return [agent["name"] for agent in site_agents["agents"]]


def test_a_person_none_of_whose_roles_any_agent_takes_is_offered_no_agent(monkeypatch):
	Site(monkeypatch, roles=("Stock User",))

	assert api.agents()["agents"] == []


def test_a_person_one_of_whose_roles_one_agent_takes_is_offered_that_agent(monkeypatch):
	Site(monkeypatch, roles=("Accounts User",), agents={**HELPER, "buyer": record("Buyer", "Purchase User")})

	assert api.agents()["agents"] == [{"name": "helper", "title": "Helper"}]


def test_a_person_with_two_agents_gets_the_sites_first_agent_first_then_by_title(monkeypatch):
	agents = {
		"zeta": record("Zeta", "Sales User"),
		"buyer": record("Buyer", "Sales User"),
		"helper": record("Helper", "Sales User"),
		"alpha": record("", "Sales User"),
	}
	Site(monkeypatch, agents=agents, conf={"hub_agno_url": AGNO, "hub_ask_ai_agent": "helper"})

	assert offered(api.agents()) == ["helper", "alpha", "buyer", "zeta"]


@pytest.mark.parametrize(
	"changes",
	[
		pytest.param({"kind": "Workflow"}, id="a workflow"),
		pytest.param({"service": "Open WebUI"}, id="an Open WebUI agent"),
		pytest.param({"enabled": 0}, id="turned off"),
		pytest.param({"listed": 0}, id="no longer listed"),
		pytest.param({"runs_on": "Open WebUI"}, id="still running on Open WebUI"),
	],
)
def test_an_agent_the_chat_cannot_talk_to_is_not_offered(monkeypatch, changes):
	Site(monkeypatch, agents={**HELPER, "other": record("Other", "Sales User", **changes)})

	assert offered(api.agents()) == ["helper"]


def test_an_agents_own_user_is_offered_no_agent(monkeypatch):
	Site(monkeypatch, user="hub-ai-helper@erp.invalid", agents={"helper": record("Helper", "All")})

	assert api.agents()["agents"] == []


@pytest.mark.parametrize(
	("user_type", "desk"),
	[pytest.param("System User", True, id="staff"), pytest.param("Website User", False, id="website user")],
)
def test_the_chat_learns_whether_the_person_has_the_desk_and_whether_the_site_is_connected(
	monkeypatch, user_type, desk
):
	Site(monkeypatch, user_type=user_type, conf={})

	assert (api.agents()["desk"], api.agents()["connected"]) == (desk, False)


class FakeChats:
	"""Agno's sessions as AgnoChats reads them, and the note each read signed in with."""

	SCOPES = AgnoChats.SCOPES
	notes: ClassVar[list[str]] = []

	def __init__(self, url, note, agent_id, person):
		FakeChats.notes.append(note)
		self.where = (url, agent_id, person)

	def list(self, *, limit):
		return [OldChat(id="thread-1", title="Which orders are late?", updated=None)]

	def messages(self, thread):
		if thread == "lost":
			raise AgnoError("Agno answered HTTP 404")

		return [ChatMessage(id="m-1", role="user", content="Which orders are late?")]


@pytest.fixture
def chats(monkeypatch):
	FakeChats.notes = []
	monkeypatch.setattr(api, "AgnoChats", FakeChats)
	return FakeChats


def test_the_old_chats_are_the_persons_own_read_with_a_note_that_may_only_read_sessions(monkeypatch, chats):
	Site(monkeypatch)

	answer = api.chats(agent="helper")

	assert answer == [{"id": "thread-1", "title": "Which orders are late?", "updated": None}]
	claims = jwt.decode(chats.notes[0], KEY.public_key(), algorithms=["EdDSA"], audience="hub-agno")
	assert (claims["sub"], claims["act"], claims["scopes"]) == (PERSON, {"sub": "helper"}, ["sessions:read"])


def test_an_old_chat_comes_back_as_ag_ui_messages(monkeypatch, chats):
	Site(monkeypatch)

	assert api.chat(agent="helper", thread="thread-1") == [
		{"id": "m-1", "role": "user", "content": "Which orders are late?"}
	]


def test_the_old_chats_of_an_agent_the_person_may_not_use_are_refused(monkeypatch, chats):
	Site(monkeypatch, roles=("Stock User",))

	with pytest.raises(Errors.PermissionError):
		api.chats(agent="helper")

	assert chats.notes == []


def test_an_old_chat_agno_cannot_give_is_an_error_that_says_so(monkeypatch, chats):
	Site(monkeypatch)

	with pytest.raises(Errors.ServiceUnavailableError, match="could not open this chat"):
		api.chat(agent="helper", thread="lost")
