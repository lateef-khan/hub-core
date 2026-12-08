# License: MIT

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentReply:
	"""What an agent or a workflow answered one question, from Open WebUI or Agno.

	`text` is the agent's last words, or the JSON of `data`, the structured answer (Agno only). `tools` are the tools
	the agent called, in order; `run_id` is Agno's id of the run, for the log.
	"""

	text: str
	tools: list[str] = field(default_factory=list)
	seconds: float = 0.0
	data: dict | list | None = None
	run_id: str = ""
