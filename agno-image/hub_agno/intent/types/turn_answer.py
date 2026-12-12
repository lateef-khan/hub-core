from typing import Any, Literal

from pydantic import BaseModel, Field


class TurnAnswer(BaseModel):
	"""The content of a router run: the words for the caller and what the turn did.

	`route` is how the turn answered: `answer` (a template), `ask` (a question the next sentence answers) or `agent`.
	`data` holds the method's answer or a transfer (`action`, `department`, `note`). The step wrapper adds `no_match`
	and `seconds`.
	"""

	text: str | None
	data: dict[str, Any] = Field(default_factory=dict)
	intent: str
	score: float
	route: Literal["answer", "ask", "agent"]
	prefetched: bool = False
	no_match: int = 0
	seconds: dict[str, float] = Field(default_factory=dict)
