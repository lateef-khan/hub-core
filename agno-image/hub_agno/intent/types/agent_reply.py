from dataclasses import dataclass


@dataclass(frozen=True)
class AgentReply:
	"""The agent's turn: its words, the plan for the voice, the transfer its `transfer` tool set, and the tools it
	called, in order."""

	text: str | None
	plan: str | None = None
	transfer: dict[str, str] | None = None
	tools: tuple[str, ...] = ()
