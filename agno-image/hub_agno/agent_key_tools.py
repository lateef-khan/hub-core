"""MCP tools sent with the key of the one agent that uses them, and the run note the ERP's Ask AI calls carry.

An import reads no key: the AgentOS gives each toolkit its agent's key when it starts (app/company_agents.py). Read
agno-image/README.md.
"""

from contextvars import ContextVar

from agno.tools.mcp import MCPTools

RUN_NOTE: ContextVar[str] = ContextVar("hub_run_note", default="")
RUN_NOTE_HEADER = "X-Hub-Run-Note"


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
