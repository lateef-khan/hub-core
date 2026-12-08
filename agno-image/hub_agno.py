"""Hub Core's helpers for a company's Agno agents: the company's model, and the ERP's MCP tools signed in as the agent.

Everything else in an agent file is plain Agno (https://docs.agno.com/). An agent file never names an address or a
key, so a key can only go to its own service. An import reads no key: the AgentOS gives each toolkit its agent's key
when it starts (app/company_agents.py). Read agno-image/README.md.
"""

import os
from contextvars import ContextVar

from agno.models.openai.like import OpenAILike
from agno.tools.mcp import MCPTools

# The ERP container on the stack's edge network, as Open WebUI reaches it (docs/erp-app/ai-agent-users.md).
ERP_MCP_URL = "http://erpnext:8080/api/v2/mcp"
# `just erpnext setup` writes each agent's key as ERPNEXT_AGENT_AUTH_<AGENT>.
ERP_KEY_NAME = "ERPNEXT_AGENT_AUTH"
# The ERP's run note of the request a run serves (app/run_note.py): who the agent works for. Empty: no note.
RUN_NOTE: ContextVar[str] = ContextVar("hub_run_note", default="")
RUN_NOTE_HEADER = "X-Hub-Run-Note"


def required_setting(name: str, what: str) -> str:
	"""Return the environment variable, or stop with a message that names it."""
	value = os.environ.get(name, "").strip()

	if not value:
		raise SystemExit(f"{name} is not set. The Hub's AgentOS needs it: {what}.")

	return value


def company_model() -> OpenAILike:
	"""Return the company's model: any OpenAI-compatible server, from MODEL_BASE_URL, MODEL_API_KEY and MODEL_ID."""
	return OpenAILike(
		base_url=required_setting(
			"MODEL_BASE_URL", "the base URL of the company's OpenAI-compatible model server"
		),
		api_key=required_setting("MODEL_API_KEY", "the key of the company's model server"),
		id=required_setting("MODEL_ID", "the name of the company's model at its server"),
	)


class AgentKeyTools(MCPTools):
	"""An MCP server's tools, sent with the key of the one agent that uses them.

	A service that reads each agent as its own user gives each agent its own key, <key_name>_<AGENT>. The key comes
	from the agent's id, never from the agent file: app/company_agents.py sets agent_id when it loads the agents, and
	key when the AgentOS starts. A service that checks the ERP's run note (`sends_run_note`) also gets the note of the
	request the run serves.
	"""

	def __init__(
		self, name: str, url: str, key_name: str, tools: list[str], *, sends_run_note: bool = False
	) -> None:
		super().__init__(
			name=name,
			url=url,
			transport="streamable-http",
			include_tools=list(tools),
			header_provider=self.authorization,
		)
		self.key_name = key_name
		self.sends_run_note = sends_run_note
		self.agent_id: str | None = None
		self.key = ""

	def authorization(self) -> dict[str, str]:
		"""Return the agent's Authorization header, and the run note when there is one. Agno asks on the handshake and
		once for each run, in the request the run serves."""
		headers = {"Authorization": self.key} if self.key else {}

		if self.sends_run_note and RUN_NOTE.get():
			headers[RUN_NOTE_HEADER] = RUN_NOTE.get()

		return headers


def erp_tools(tools: list[str]) -> AgentKeyTools:
	"""Return the ERP's MCP tools of these names, for one agent. The agent's role in the ERP sets what they may read.

	ERP_MCP_URL (AGNO_ERP_MCP_URL in secrets/<env>.env) moves the address; empty, the stack's ERP.
	"""
	url = os.environ.get("ERP_MCP_URL", "").strip() or ERP_MCP_URL

	return AgentKeyTools(name="erp", url=url, key_name=ERP_KEY_NAME, tools=tools, sends_run_note=True)
