"""The ERP's MCP tools, signed in as the one agent that uses them. The agent's role in the ERP sets what they may read."""

import os

from hub_agno.agent_key_tools import AgentKeyTools

ERP_MCP_URL = "http://erpnext:8080/api/v2/mcp"
ERP_KEY_NAME = "ERPNEXT_AGENT_AUTH"


def erp_tools(tools: list[str]) -> AgentKeyTools:
	"""Return the ERP's MCP tools of these names, for one agent.

	ERP_MCP_URL (AGNO_ERP_MCP_URL in secrets/<env>.env) moves the address; empty, the stack's ERP.
	"""
	url = os.environ.get("ERP_MCP_URL", "").strip() or ERP_MCP_URL

	return AgentKeyTools(name="erp", url=url, key_name=ERP_KEY_NAME, tools=tools, sends_run_note=True)
