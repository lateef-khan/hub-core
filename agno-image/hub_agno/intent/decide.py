"""The rule that picks the route for one scored sentence. Pure: no Agno, no model."""

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.route import Route


def decide(intent: Intent | None, score: float, caller: Caller) -> Route:
	"""Answer from the template only when the score reaches answer_at and the intent is for this caller; from
	ask_from up, ask "did you mean" first; else the agent."""
	if intent is None or intent.answer_at is None or not intent.is_for(caller):
		return Route.AGENT

	if score >= intent.answer_at:
		return Route.ANSWER

	if intent.ask_from is not None and score >= intent.ask_from:
		return Route.CONFIRM

	return Route.AGENT
