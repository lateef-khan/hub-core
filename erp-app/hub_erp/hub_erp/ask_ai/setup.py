"""The "Agno" step of site setup: where the ERP finds the stack's AgentOS, and the agent the Ask AI chat offers first
(docs/erp-app/ask-ai/agno.md, docs/agno/erp-jobs.md).

The setup script passes the stack's Agno address (`AGNO_URL`, empty on a stack without Agno) and the Hub program's public
key (`AGNO_PROGRAM_JWT_VERIFICATION_KEY`, empty until the chat or the phone asks Agno). The agent offered first is the
entry of `hub_erp_agents` with `chat`. The address connects the ERP's agent runs and the Ask AI chat; with none, the chat
says "Not connected yet". The program's key lets the ERP take the program's run note on the agent's tool calls. A key
that is not there leaves the site config.
"""

from collections.abc import Mapping, Sequence

from frappe.installer import update_site_config

from hub_erp.ai_agents.run_checks import URL_KEY
from hub_erp.ai_agents.run_note import PROGRAM_KEY
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.ask_ai.api import AGENT_KEY

URL_ENV = "AGNO_URL"
PROGRAM_KEY_ENV = "AGNO_PROGRAM_JWT_VERIFICATION_KEY"


def apply_ask_ai(environ: Mapping[str, str], agent_list: Sequence[ListedAgent]) -> str:
	url = environ.get(URL_ENV, "").strip()
	agent = next((agent.entry.name for agent in agent_list if agent.entry.chat), "") if url else ""
	program_key = environ.get(PROGRAM_KEY_ENV, "").strip().strip('"') if url else ""

	update_site_config(URL_KEY, url or "None")
	update_site_config(AGENT_KEY, agent or "None")
	update_site_config(PROGRAM_KEY, program_key or "None")

	if not url:
		return "Agno: not connected (no agno app in the stack)."

	line = f"Agno: agent runs and Ask AI call {url}."

	if agent:
		line += f" Ask AI offers the agent {agent} first."

	if program_key:
		line += " The agents' tool calls take the Hub program's run note."

	return line
