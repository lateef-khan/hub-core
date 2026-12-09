"""The Ask AI chat's routes to the company's agents in Agno (docs/erp-app/ask-ai/agno.md).

The browser never reaches Agno: the AgentOS has no host port. These routes take the person from the session, set the
run id themselves, sign the run note (`ai_agents/run_note.py`), relay Agno's AG-UI answer as it streams, and read the
person's old chats. A person may use an agent only with one of the Ask AI roles an admin gave it on its AI Agent record.
The site is connected when its config has the Agno address (`hub_agno_url`), which site setup writes. Until then the
chat says "Not connected yet".
"""

import json
import uuid
from collections.abc import Iterator

import frappe
import httpx
from frappe import _
from pydantic import ValidationError
from werkzeug.wrappers import Response

from hub_erp.ai_agents.agent_records import AGNO, AI_AGENT
from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.run_note import make_person_note
from hub_erp.ask_ai.types.run_input import RunInput
from hub_erp.external_api.agno.client import AgnoChats
from hub_erp.external_api.agno.types.agno_error import AgnoError

URL_KEY = "hub_agno_url"
AGENT_KEY = "hub_ask_ai_agent"
CHAT_KIND = "Agent"
ASK_AI_ROLES = "ask_ai_roles"
GUEST = "Guest"
CONNECT_SECONDS = 10
ANSWER_SECONDS = 110
OLD_CHATS = 30


def connected() -> bool:
	return bool(_agno_url())


@frappe.whitelist(methods=["GET"])
def agents() -> dict:
	"""The agents the signed-in person may ask, whether the site is connected, and whether the person has the Desk:
	the Ask AI button shows only with an agent, and without the Desk the chat is a full page."""
	person = frappe.session.user

	return {
		"agents": agents_for(person),
		"connected": connected(),
		"desk": frappe.get_cached_value("User", person, "user_type") == "System User",
	}


@frappe.whitelist(methods=["POST"])
def run() -> Response:
	"""Run the agent the chat names (`?agent=`) for the signed-in person, and stream its AG-UI answer back."""
	agent = frappe.request.args.get("agent") or ""
	person, agno_url = _asker(agent)

	try:
		run_input = RunInput.model_validate_json(frappe.request.get_data())
	except ValidationError:
		frappe.throw(_("The chat sent a message the assistant cannot read."), frappe.ValidationError)

	note = make_person_note(person, agent, run_input.thread_id)
	body = run_input.for_agno(person, str(uuid.uuid4()))

	return _relay(f"{agno_url}/ask/{agent}/agui", body, note)


@frappe.whitelist(methods=["GET"])
def chats(agent: str) -> list[dict]:
	"""The signed-in person's last chats with the agent, the last one used first."""
	try:
		old = _old_chats(agent).list(limit=OLD_CHATS)
	except AgnoError:
		frappe.throw(
			_("Ask AI could not load your old chats. Try again in a minute."), frappe.ServiceUnavailableError
		)

	return [chat.model_dump(mode="json") for chat in old]


@frappe.whitelist(methods=["GET"])
def chat(agent: str, thread: str) -> list[dict]:
	"""The questions and answers of one of the signed-in person's old chats with the agent."""
	try:
		messages = _old_chats(agent).messages(thread)
	except AgnoError:
		frappe.throw(
			_("Ask AI could not open this chat. Try again in a minute."), frappe.ServiceUnavailableError
		)

	return [message.model_dump() for message in messages]


def agents_for(person: str) -> list[dict]:
	"""The agents the person may ask: an Agno agent, on and listed, that has one of the person's roles among its Ask
	AI roles. The site's own Ask AI agent comes first, then the others by title."""
	if person == GUEST or agent_of(person):
		return []

	roles = set(frappe.get_roles(person))
	allowed = {
		row.parent
		for row in frappe.get_all(
			"Has Role",
			filters={"parenttype": AI_AGENT, "parentfield": ASK_AI_ROLES},
			fields=["parent", "role"],
		)
		if row.role in roles
	}
	offered = [
		{"name": row.name, "title": row.title or row.name}
		for row in frappe.get_all(AI_AGENT, fields=["name", "title", "service", "kind", "enabled", "listed"])
		if row.name in allowed
		and row.service == AGNO
		and row.kind == CHAT_KIND
		and row.enabled
		and row.listed
	]
	first = (frappe.conf.get(AGENT_KEY) or "").strip()

	return sorted(offered, key=lambda agent: (agent["name"] != first, agent["title"].casefold()))


def _asker(agent: str) -> tuple[str, str]:
	"""Return the signed-in person and the Agno address, or refuse: a guest, an agent's own key, a site that is not
	connected, or an agent none of the person's roles may use."""
	person = frappe.session.user

	if person == GUEST or agent_of(person):
		frappe.throw(_("Ask AI is only for people signed in to the ERP."), frappe.PermissionError)

	agno_url = _agno_url()

	if not agno_url:
		frappe.throw(_("Ask AI is not connected on this site yet."), frappe.ServiceUnavailableError)

	if agent not in {offered["name"] for offered in agents_for(person)}:
		frappe.throw(
			_(
				"None of your roles may use the Ask AI agent {0}. An admin adds them on its AI Agent record."
			).format(agent),
			frappe.PermissionError,
		)

	return person, agno_url


def _old_chats(agent: str) -> AgnoChats:
	person, agno_url = _asker(agent)

	return AgnoChats(agno_url, make_person_note(person, agent, None, AgnoChats.SCOPES), agent, person)


def _agno_url() -> str:
	return (frappe.conf.get(URL_KEY) or "").strip().rstrip("/")


def _relay(url: str, body: dict, note: str) -> Response:
	"""Open the run at Agno, then hand its stream to the browser as it comes.

	The framework sends the body after the request is done, so the stream reads nothing from the database. Its one
	message a person may read is translated before the stream starts.
	"""
	client = httpx.Client(timeout=httpx.Timeout(CONNECT_SECONDS, read=ANSWER_SECONDS))
	request = client.build_request(
		"POST", url, json=body, headers={"Authorization": f"Bearer {note}", "Accept": "text/event-stream"}
	)

	try:
		answer = client.send(request, stream=True)
	except httpx.HTTPError:
		client.close()
		frappe.throw(
			_("Ask AI could not reach the assistant. Try again in a minute."), frappe.ServiceUnavailableError
		)

	if answer.status_code != 200:
		answer.close()
		client.close()
		frappe.throw(
			_("The assistant refused the question (HTTP {0}).").format(answer.status_code),
			frappe.ServiceUnavailableError,
		)

	stopped = _("The answer stopped: the assistant did not answer in time.")

	def stream() -> Iterator[bytes]:
		try:
			yield from answer.iter_raw()
		except httpx.HTTPError:
			yield f"data: {json.dumps({'type': 'RUN_ERROR', 'message': stopped})}\n\n".encode()
		finally:
			answer.close()
			client.close()

	return Response(
		stream(),
		mimetype="text/event-stream",
		headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
	)
