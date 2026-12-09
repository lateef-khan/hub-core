# License: MIT
"""TO BE DELETED when Open WebUI goes away, with the Runs On field of AI Agent: the switch that picks Open WebUI or
Agno for an agent while the company moves its agents to Agno. An admin flips it back in one click, with no deploy
(docs/agno/erp-jobs.md).

	if uses_agno("mail-drafter"):
		reply = call_agent("mail-drafter", EmailInput(...))
	else:
		...  the job's Open WebUI path, TO BE DELETED with it
"""

import frappe

from hub_erp.ai_agents.agent_records import AGNO, AI_AGENT


def uses_agno(agent: str) -> bool:
	"""Whether the AI Agent record of `agent` runs it on Agno. An agent with no record runs on Open WebUI."""
	return frappe.db.get_value(AI_AGENT, agent, "runs_on") == AGNO
