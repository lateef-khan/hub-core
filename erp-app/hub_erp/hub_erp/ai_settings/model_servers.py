# License: MIT
"""The model servers and each Agno agent's effort, as Agno reads them every minute (docs/erp-app/ai-settings.md).

AI Settings is the only home of the model keys. Only a call signed with Agno's own key gets them: a call with no good
note gets 401.
"""

import frappe

from hub_erp.ai_agents.agent_records import AGNO, AI_AGENT
from hub_erp.ai_settings.agno_key import HEADER, agno_key, check_agno_note
from hub_erp.ai_settings.types.agno_note_error import AgnoNoteError

AI_SETTINGS = "AI Settings"
SERVERS_TABLE = "model_servers"


@frappe.whitelist(allow_guest=True, methods=["GET"])
def model_servers() -> dict:
	try:
		check_agno_note(agno_key().public_key(), frappe.get_request_header(HEADER) or "")
	except AgnoNoteError as error:
		raise frappe.AuthenticationError(str(error)) from None

	return read_settings()


def read_settings() -> dict:
	"""Return the servers in their order, each with its key, and the effort of each Agno agent that has one."""
	settings = frappe.get_single(AI_SETTINGS)
	servers = [
		{
			"address": row.address,
			"key": row.get_password("api_key", raise_exception=False) or "",
			"model": row.model,
		}
		for row in settings.get(SERVERS_TABLE) or []
	]
	efforts = {
		agent.name: agent.effort.lower()
		for agent in frappe.get_all(
			AI_AGENT, filters={"service": AGNO, "effort": ["is", "set"]}, fields=["name", "effort"]
		)
	}

	return {"servers": servers, "efforts": efforts}
