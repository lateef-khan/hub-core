"""The Ask AI chat's routes to the company's agents in Agno (docs/erp-app/ask-ai/agno.md).

The AgentOS has no host port: the browser reaches only its AG-UI routes, through the ERP's nginx. These routes take the
person from the session, choose the run id, sign the run note for that one run (`ai_agents/run_note.py`), and read the
person's old chats. A person may use an agent only with one of the Ask AI roles an admin gave it on its AI Agent record.
The site is connected when its config has the Agno address (`hub_agno_url`), which site setup writes. Until then the
chat says "Not connected yet".
"""

import uuid
from urllib.parse import quote

import frappe
from frappe import _

from hub_erp.ai_agents.agent_records import AI_AGENT
from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.run_checks import FIELDS, agno_url, record_refusal
from hub_erp.ai_agents.run_note import make_person_note
from hub_erp.external_api.agno.client import AgnoChats
from hub_erp.external_api.agno.types.agno_error import AgnoError

AGENT_KEY = "hub_ask_ai_agent"
CHAT_KIND = "Agent"
ASK_AI_ROLES = "ask_ai_roles"
GUEST = "Guest"
STREAM_PATH = "/ask-ai/"
OLD_CHATS = 30


def connected() -> bool:
	return bool(agno_url())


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
def start(agent: str, thread: str) -> dict:
	"""Let the signed-in person ask the agent once, in the chat thread `thread`: return the run's id, its run note and
	the address the browser posts the run to. The ERP's nginx passes that address on to the agent's AG-UI route in Agno,
	which takes the run only with this id, this thread, the note's person and no browser tool."""
	person, _url = _asker(agent)

	if not thread:
		frappe.throw(_("The chat sent a message the assistant cannot read."), frappe.ValidationError)

	run_id = str(uuid.uuid4())

	return {
		"run_id": run_id,
		"note": make_person_note(person, agent, thread, run=run_id),
		"url": f"{STREAM_PATH}{quote(agent, safe='')}",
	}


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
	"""The agents the person may ask: an agent, not a workflow, that the ERP may run on Agno (`record_refusal`), with
	one of the person's roles among its Ask AI roles. The site's own Ask AI agent comes first, then the others by title."""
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
		for row in frappe.get_all(AI_AGENT, fields=["name", "title", *FIELDS])
		if row.name in allowed and row.kind == CHAT_KIND and not record_refusal(row.name, row)
	]
	first = (frappe.conf.get(AGENT_KEY) or "").strip()

	return sorted(offered, key=lambda agent: (agent["name"] != first, agent["title"].casefold()))


def _asker(agent: str) -> tuple[str, str]:
	"""Return the signed-in person and the Agno address, or refuse: a guest, an agent's own key, a site that is not
	connected, or an agent none of the person's roles may use."""
	person = frappe.session.user

	if person == GUEST or agent_of(person):
		frappe.throw(_("Ask AI is only for people signed in to the ERP."), frappe.PermissionError)

	url = agno_url()

	if not url:
		frappe.throw(_("Ask AI is not connected on this site yet."), frappe.ServiceUnavailableError)

	if agent not in {offered["name"] for offered in agents_for(person)}:
		frappe.throw(
			_(
				"None of your roles may use the Ask AI agent {0}. An admin adds them on its AI Agent record."
			).format(agent),
			frappe.PermissionError,
		)

	return person, url


def _old_chats(agent: str) -> AgnoChats:
	person, url = _asker(agent)

	return AgnoChats(url, make_person_note(person, agent, None, AgnoChats.SCOPES), agent, person)
