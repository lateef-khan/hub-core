"""The rule that picks the route for one scored sentence. Pure: no Agno, no model."""

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.route import Route


def decide(intent: Intent | None, score: float, caller: Caller) -> Route:
	"""Answer from the template only when the score reaches answer_at and this caller may use the intent; from
	ask_from up, ask "did you mean" first; else the agent. Who may see which record is the ERP method's own check."""
	if intent is None or intent.answer_at is None:
		return Route.AGENT

	if intent.audience == "staff" and (
		caller.audience != "staff" or (intent.roles and not set(intent.roles) & set(caller.roles))
	):
		return Route.AGENT

	if intent.audience == "customer" and caller.audience != "customer":
		return Route.AGENT

	if score >= intent.answer_at:
		return Route.ANSWER

	if intent.ask_from is not None and score >= intent.ask_from:
		return Route.CONFIRM

	return Route.AGENT
