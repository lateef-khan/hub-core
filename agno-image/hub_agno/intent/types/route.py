from enum import Enum


class Route(Enum):
	"""What answers one scored sentence: the intent's template, a "did you mean" question first, or the agent."""

	ANSWER = "answer"
	CONFIRM = "confirm"
	AGENT = "agent"
