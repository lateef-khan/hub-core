from dataclasses import dataclass

from hub_agno.intent.types.caller import Caller


@dataclass(frozen=True)
class AgentAsk:
	"""One agent turn: the caller's words, who asks, the call so far, the turn's topics and the agent's own session."""

	text: str
	caller: Caller
	transcript: tuple[str, ...]
	topics: tuple[str, ...]
	session_id: str | None
