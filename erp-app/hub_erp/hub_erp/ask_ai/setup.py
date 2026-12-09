"""The "Agno" step of site setup: where the ERP finds the stack's AgentOS, and the agent the Ask AI chat offers first
(docs/erp-app/ask-ai/agno.md, docs/agno/erp-jobs.md).

The setup script passes the stack's Agno address (`AGNO_URL`, empty without the company's `agno/agents/`) and the agent
the company names for Ask AI (`ASK_AI_AGENT`, from `ASK_AI` in agno/agents/__init__.py). The address connects the ERP's
agent runs and the Ask AI chat; with none, the chat says "Not connected yet". A key that is not given leaves the site
config.
"""

from collections.abc import Mapping

from frappe.installer import update_site_config

from hub_erp.ai_agents.run_checks import URL_KEY
from hub_erp.ask_ai.api import AGENT_KEY

URL_ENV = "AGNO_URL"
AGENT_ENV = "ASK_AI_AGENT"


def apply_ask_ai(environ: Mapping[str, str]) -> str:
	url = environ.get(URL_ENV, "").strip()
	agent = environ.get(AGENT_ENV, "").strip() if url else ""

	update_site_config(URL_KEY, url or "None")
	update_site_config(AGENT_KEY, agent or "None")

	if not url:
		return "Agno: not connected (no agno/agents/ in the stack)."

	if not agent:
		return f"Agno: agent runs and Ask AI call {url}."

	return f"Agno: agent runs and Ask AI call {url}. Ask AI offers the agent {agent} first."
