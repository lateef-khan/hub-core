# License: MIT
"""The Ask AI chat's one route to the site's Ask AI agent in Agno (docs/erp-app/ask-ai/agno.md).

The browser never reaches Agno: the AgentOS has no host port. This route takes the person from the Desk session, sets
the run id itself, signs the run note (`ai_agents/run_note.py`) and relays Agno's AG-UI answer as it streams. The site
is connected when its config has the Agno address (`hub_agno_url`) and the agent (`hub_ask_ai_agent`); site setup
writes both. Until then the chat says "Not connected yet".
"""

import json
import uuid
from collections.abc import Iterator

import frappe
import httpx
from frappe import _
from pydantic import ValidationError
from werkzeug.wrappers import Response

from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.run_note import make_person_note
from hub_erp.ask_ai.types.run_input import RunInput

URL_KEY = "hub_agno_url"
AGENT_KEY = "hub_ask_ai_agent"
CONNECT_SECONDS = 10
# nginx in front of the ERP cuts a quiet answer at 120 seconds (PROXY_READ_TIMEOUT in hub/erpnext/compose.yaml) and
# sends no end. The route stops waiting first, so the chat gets AG-UI's RUN_ERROR and can say why.
ANSWER_SECONDS = 110


def connected() -> bool:
	return bool(_settings())


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: whether the chat talks to Agno, or says "Not connected yet"."""
	bootinfo["hub_ask_ai_connected"] = connected()


@frappe.whitelist(methods=["POST"])
def run() -> Response:
	"""Run the Ask AI agent for the signed-in person, and stream its AG-UI answer back."""
	person = frappe.session.user

	if frappe.get_cached_value("User", person, "user_type") != "System User" or agent_of(person):
		frappe.throw(_("Ask AI is only for staff signed in to the ERP."), frappe.PermissionError)

	settings = _settings()

	if not settings:
		frappe.throw(_("Ask AI is not connected on this site yet."), frappe.ServiceUnavailableError)

	agno_url, agent = settings

	try:
		run_input = RunInput.model_validate_json(frappe.request.get_data())
	except ValidationError:
		frappe.throw(_("The chat sent a message the assistant cannot read."), frappe.ValidationError)

	note = make_person_note(person, agent, run_input.thread_id)
	body = run_input.for_agno(person, str(uuid.uuid4()))

	return _relay(f"{agno_url}/ask/{agent}/agui", body, note)


def _settings() -> tuple[str, str] | None:
	agno_url = (frappe.conf.get(URL_KEY) or "").strip().rstrip("/")
	agent = (frappe.conf.get(AGENT_KEY) or "").strip()

	return (agno_url, agent) if agno_url and agent else None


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
			# AG-UI's own error event, so the chat says the run failed.
			yield f"data: {json.dumps({'type': 'RUN_ERROR', 'message': stopped})}\n\n".encode()
		finally:
			answer.close()
			client.close()

	return Response(
		stream(),
		mimetype="text/event-stream",
		headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
	)
