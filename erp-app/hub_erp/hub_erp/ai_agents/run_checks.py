# License: MIT
"""What the ERP checks before it runs an agent of `hub_erp_agents` on Agno (docs/agno/erp-jobs.md). It imports no Agno
code, so the every-minute schedule and the Run Now button load fast."""

from types import SimpleNamespace

import frappe
from frappe import _

from hub_erp.ai_agents.agent_records import AGNO, AI_AGENT
from hub_erp.ai_agents.types.agent_run_error import AgentRunError

URL_KEY = "hub_agno_url"
FIELDS = ["service", "kind", "listed", "enabled", "runs_on", "items"]


def agno_url() -> str:
	"""The site's Agno address, which site setup writes when the stack has Agno. Empty: not connected."""
	return (frappe.conf.get(URL_KEY) or "").strip().rstrip("/")


def runnable(agent: str) -> SimpleNamespace:
	"""Return the AI Agent record of `agent` when the ERP may run it on Agno now. Raise AgentRunError otherwise."""
	record = frappe.db.get_value(AI_AGENT, agent, FIELDS, as_dict=True)
	refusal = refusal_of(agent, record)

	if refusal:
		raise AgentRunError(refusal)

	return record


def refusal_of(agent: str, record) -> str | None:
	"""Why the ERP may not run `agent` on Agno now, in words, or None."""
	refusal = record_refusal(agent, record)

	if refusal:
		return refusal

	if not agno_url():
		return _("This site is not connected to Agno: its config has no {0}. Site setup writes it.").format(
			URL_KEY
		)

	return None


def record_refusal(agent: str, record) -> str | None:
	"""Why the AI Agent record of `agent` does not let the ERP run it on Agno, in words, or None. The Ask AI chat
	offers only an agent with no such reason."""
	if not record:
		return _("{0} has no AI Agent record. Site setup makes it from hub_erp_agents.").format(agent)

	if record.service != AGNO:
		return _("{0} is an Open WebUI agent. Only an agent of hub_erp_agents runs on Agno.").format(agent)

	if not record.listed:
		return _("No app lists {0} in hub_erp_agents any more.").format(agent)

	if not record.enabled:
		return _("{0} is turned off: its AI Agent record is not Enabled.").format(agent)

	if record.runs_on != AGNO:
		return _("{0} runs on Open WebUI. Set Runs On to Agno on its AI Agent record first.").format(agent)

	return None
