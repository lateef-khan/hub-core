"""The router's choice for one sentence: which step answers it, and how.

An open question is answered first. Then another intent's signal slot (a case number in a fault sentence) asks "did
you mean" that intent; an unclear call past `no_match_limit` goes to a person; a middle score asks "did you mean";
else `decide` picks the template or the agent.
"""

from hub_agno.intent.decide import decide
from hub_agno.intent.lookups import is_real
from hub_agno.intent.open_questions import QUESTION, answer_open
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.open_question import OpenQuestion
from hub_agno.intent.types.route import Route
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.score import Score
from hub_agno.intent.types.turn import Turn

HISTORY = 6


async def pick(parts: RouterParts, text: str, state: dict, call: str) -> Turn:
	"""Return the turn for the sentence. It keeps the caller's last sentences in the session's `history`."""
	caller = Caller.from_state(state)
	state["history"] = [*(state.get("history") or []), text][-HISTORY:]
	score = parts.classify(text)
	intent = parts.config.intents.get(score.label)
	slots = intent.find_slots(text) if intent is not None else {}

	if (turn := answer_open(parts, state, text, score, caller)) is not None:
		return turn

	route = Route.AGENT if score.label == parts.config.fallback_label else decide(intent, score.score, caller)

	if signal := await signal_of(parts, text, score, slots, route, caller, call):
		label, signal_score, signal_slots = signal
		asked = OpenQuestion(
			kind="did_you_mean",
			label=label,
			score=signal_score,
			text=text,
			slots=signal_slots,
			ranked=list(score.ranked),
			instead=score.label,
			instead_score=score.score,
		)
		state[QUESTION] = asked.model_dump()

		return Turn("say", label, signal_score, text, signal_slots, say="did_you_mean")

	limit = parts.config.no_match_limit

	if score.label == parts.config.fallback_label and limit is not None and state.get("no_match", 0) >= limit:
		return Turn("say", score.label, score.score, text, say="no_match_transfer")

	if route == Route.CONFIRM:
		asked = OpenQuestion(
			kind="did_you_mean",
			label=score.label,
			score=score.score,
			text=text,
			slots=slots,
			ranked=list(score.ranked),
		)
		state[QUESTION] = asked.model_dump()

		return Turn("say", score.label, score.score, text, slots, say="did_you_mean")

	return Turn(
		"answer" if route == Route.ANSWER else "agent", score.label, score.score, text, slots, score.ranked
	)


async def signal_of(
	parts: RouterParts,
	text: str,
	score: Score,
	slots: dict[str, str],
	route: Route,
	caller: Caller,
	call: str,
) -> tuple[str, float, dict[str, str]] | None:
	"""Return another intent whose signal slot is in the words and real, when the winner found no value of its own:
	(that intent, its score, its slots), the best scored if several. Never over a request for a person."""
	winner = parts.config.intents.get(score.label)

	if slots or (winner is not None and winner.person and route == Route.ANSWER):
		return None

	scores = dict(score.ranked)
	found = []

	for label, intent in parts.config.intents.items():
		if label == score.label or not intent.signals or decide(intent, 1.0, caller) != Route.ANSWER:
			continue

		theirs = intent.find_slots(text)

		for slot in intent.signals:
			if slot in theirs and await is_real(parts, call, caller, label, slot, theirs[slot]):
				found.append((label, scores.get(label, 0.0), theirs))
				break

	return max(found, key=lambda each: each[1]) if found else None
