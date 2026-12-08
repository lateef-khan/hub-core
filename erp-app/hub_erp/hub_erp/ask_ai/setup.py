# License: MIT
"""The "Ask AI" step of site setup: where the chat finds its agent (docs/erp-app/ask-ai/agno.md).

The setup script passes the stack's Agno address (`AGNO_URL`, empty without the `agno` app) and the agent the company
names for Ask AI (`ASK_AI_AGENT`, from `ASK_AI` in agno/agents/__init__.py). Both set: the site is connected. Either
empty: both keys leave the site config, and the chat says "Not connected yet".
"""

from collections.abc import Mapping

from frappe.installer import update_site_config

from hub_erp.ask_ai.api import AGENT_KEY, URL_KEY

URL_ENV = "AGNO_URL"
AGENT_ENV = "ASK_AI_AGENT"


def apply_ask_ai(environ: Mapping[str, str]) -> str:
	url = environ.get(URL_ENV, "").strip()
	agent = environ.get(AGENT_ENV, "").strip()

	if not url or not agent:
		# The framework takes a key away when its value is the text "None".
		update_site_config(URL_KEY, "None")
		update_site_config(AGENT_KEY, "None")
		return "Ask AI: not connected (no Agno app, or no ASK_AI agent in agno/agents/)."

	update_site_config(URL_KEY, url)
	update_site_config(AGENT_KEY, agent)

	return f"Ask AI: the agent {agent} at {url}."
