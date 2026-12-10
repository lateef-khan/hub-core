"""MCP tools sent with the key of the one entry of agents.json whose code makes them, and the run note the ERP's calls
carry.

An import reads no key: the AgentOS gives each toolkit its entry's key when it starts (app/company_agents.py). Read
agno-image/README.md.
"""

from contextvars import ContextVar

from agno.tools.mcp import MCPTools

from hub_agno.types.loading_entry import LoadingEntry

RUN_NOTE: ContextVar[str] = ContextVar("hub_run_note", default="")
RUN_NOTE_HEADER = "X-Hub-Run-Note"
LOADING_ENTRY: ContextVar[LoadingEntry | None] = ContextVar("hub_loading_entry", default=None)


class AgentKeyTools(MCPTools):
	"""An MCP server's tools, sent with the key of the one entry whose module made them.

	A service that reads each agent as its own user gives each agent its own key, <key_name>_<AGENT>. The toolkit
	belongs to the entry the loader is importing when the toolkit is made, on the entry's agent, on an inner agent of
	its workflow or in a code step alike; the AgentOS sets `key` when it starts. A service that checks the ERP's run
	note (`sends_run_note`) also gets the note of the request the run serves.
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
		self.key = ""
		loading = LOADING_ENTRY.get()
		self.agent_id: str | None = loading.name if loading else None

		if loading:
			loading.keyed_tools.append(self)

	def authorization(self) -> dict[str, str]:
		"""Return the agent's Authorization header, and the run note when there is one. Agno asks on the handshake and
		once for each run, in the request the run serves."""
		headers = {"Authorization": self.key} if self.key else {}

		if self.sends_run_note and RUN_NOTE.get():
			headers[RUN_NOTE_HEADER] = RUN_NOTE.get()

		return headers
