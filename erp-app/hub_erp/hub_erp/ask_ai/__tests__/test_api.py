"""The Ask AI route: a person signed in to the Desk asks the site's Ask AI agent in Agno, and the route, not the browser,
says who the person is and which run it is (docs/erp-app/ask-ai/agno.md). Agno is a fake here (httpx's MockTransport)."""

import functools
import json
from types import SimpleNamespace
from unittest import mock

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_agents import run_note
from hub_erp.ask_ai import api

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


class Errors:
	PermissionError = type("PermissionError", (Exception,), {})
	ServiceUnavailableError = type("ServiceUnavailableError", (Exception,), {})
	ValidationError = type("ValidationError", (Exception,), {})


class Site:
	"""The signed-in user and their roles, the site's Ask AI settings, the AI Agent records with their Ask AI roles,
	the posted body and a fake Agno that records what it got."""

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
		agno=None,
	):
		self.sent: list[httpx.Request] = []
		self.agno = agno or (lambda request: httpx.Response(200, stream=httpx.ByteStream(AGNO_STREAM)))
		frappe = mock.MagicMock()
		monkeypatch.setattr(api, "frappe", frappe)
		frappe.session = SimpleNamespace(user=user)
		frappe.get_cached_value = lambda doctype, name, field: user_type
		agents = {"helper": ["Sales User", "Accounts User"]} if agents is None else agents
		frappe.db.exists = lambda doctype, name: doctype == "AI Agent" and name in agents
		frappe.get_cached_doc = lambda doctype, name: SimpleNamespace(
			ask_ai_roles=[SimpleNamespace(role=role) for role in agents[name]]
		)
		frappe.get_roles = lambda person: [*roles, "All", "Desk User"] if person == user else []
		frappe.conf = conf if conf is not None else {"hub_agno_url": AGNO, "hub_ask_ai_agent": "helper"}
		frappe.request = SimpleNamespace(get_data=lambda: json.dumps(body).encode())
		for name in ("PermissionError", "ServiceUnavailableError", "ValidationError"):
			setattr(frappe, name, getattr(Errors, name))

		def throw(message, exc=Exception, **_kwargs):
			raise exc(message)

		frappe.throw = throw
		monkeypatch.setattr(run_note, "site_key", lambda: KEY)
		monkeypatch.setattr(
			api.httpx, "Client", functools.partial(httpx.Client, transport=httpx.MockTransport(self.answer))
		)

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


@pytest.mark.parametrize(
	("user", "user_type"),
	[
		pytest.param("Guest", "Website User", id="signed out"),
		pytest.param("buyer@example.com", "Website User", id="a website user"),
		pytest.param("hub-ai-helper@erp.invalid", "System User", id="an AI agent's key"),
	],
)
def test_only_a_person_signed_in_to_the_desk_may_ask(monkeypatch, user, user_type):
	site = Site(monkeypatch, user=user, user_type=user_type)

	with pytest.raises(Errors.PermissionError):
		api.run()

	assert site.sent == []


def test_a_person_with_one_of_the_ask_ai_roles_of_the_agents_record_may_ask(monkeypatch):
	site = Site(monkeypatch, roles=("Accounts User",))

	body_of(api.run())

	assert len(site.sent) == 1


@pytest.mark.parametrize(
	("roles", "agents"),
	[
		pytest.param(("Stock User",), None, id="none of its roles"),
		pytest.param(("Sales User",), {}, id="no record"),
	],
)
def test_a_person_without_one_of_the_ask_ai_roles_of_the_agents_record_is_refused(monkeypatch, roles, agents):
	site = Site(monkeypatch, roles=roles, agents=agents)

	with pytest.raises(Errors.PermissionError, match="None of your roles may use the Ask AI agent helper"):
		api.run()

	assert site.sent == []


@pytest.mark.parametrize(
	"conf",
	[
		pytest.param({}, id="nothing set"),
		pytest.param({"hub_agno_url": AGNO}, id="no agent"),
		pytest.param({"hub_ask_ai_agent": "helper"}, id="no address"),
	],
)
def test_a_site_without_the_agno_address_and_agent_is_not_connected_and_calls_nothing(monkeypatch, conf):
	site = Site(monkeypatch, conf=conf)

	with pytest.raises(Errors.ServiceUnavailableError, match="not connected"):
		api.run()

	assert site.sent == []
	assert api.connected() is False


def test_a_site_with_both_is_connected(monkeypatch):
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
