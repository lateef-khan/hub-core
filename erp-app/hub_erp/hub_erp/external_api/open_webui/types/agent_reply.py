# License: MIT

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentReply:
	"""What the agent answered one question: its text, the tools it called in order, and how long the answer took."""

	text: str
	tools: list[str] = field(default_factory=list)
	seconds: float = 0.0
