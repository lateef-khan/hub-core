"""The answer to the question the router asked last: a slot it asked for, "did you mean", or "still transfer?".

Each question lives in the session until the next sentence. A request for a person wins over a slot ask and over "did
you mean". An answer the router cannot read is a new question, after one more try for "still transfer?".
"""

from hub_agno.intent.classifier import NO, YES
from hub_agno.intent.decide import decide
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.open_question import OpenQuestion
from hub_agno.intent.types.pending_ask import PendingAsk
from hub_agno.intent.types.route import Route
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.score import Score
from hub_agno.intent.types.turn import Turn

QUESTION = "question"
PENDING = "pending"


def answer_open(parts: RouterParts, state: dict, text: str, score: Score, caller: Caller) -> Turn | None:
	"""Return the turn that answers the open question, or None when the sentence is a new question."""
	if (question := state.pop(QUESTION, None)) is not None:
		question = OpenQuestion.model_validate(question)

		if question.kind == "transfer":
			return transfer_answer(parts, state, question, text, score)

		if not wants_person(parts, score, caller):
			return did_you_mean_answer(parts, question, text, score, caller)

	if (pending := state.pop(PENDING, None)) is not None and not wants_person(parts, score, caller):
		return pending_answer(parts, PendingAsk.model_validate(pending), text)

	return None


def wants_person(parts: RouterParts, score: Score, caller: Caller) -> bool:
	intent = parts.config.intents.get(score.label)

	return intent is not None and intent.transfer and decide(intent, score.score, caller) == Route.ANSWER


def heard(parts: RouterParts, text: str, score: Score) -> str | None:
	"""Return yes or no when the yes/no model scores one of them at confirm_at or more; with no yes/no model, the
	intent model's own scores."""
	read = parts.yes_no(text) if parts.yes_no is not None else score
	scores = dict(read.ranked) if read.ranked else {read.label: read.score}
	best = max((YES, NO), key=lambda label: scores.get(label, 0.0))

	return best if scores.get(best, 0.0) >= parts.config.confirm_at else None


def transfer_answer(
	parts: RouterParts, state: dict, question: OpenQuestion, text: str, score: Score
) -> Turn | None:
	said = heard(parts, text, score)
	values = {"department": question.department}

	if said == YES and question.move is not None:
		return Turn(
			"say", question.label, question.score, question.text, say="transfer_now", data=question.move
		)

	if said == YES:
		return Turn(
			"answer",
			question.label,
			question.score,
			question.text,
			question.slots,
			tuple(question.ranked),
			confirmed=True,
		)

	if said == NO:
		return Turn("say", question.label, question.score, text, say="confirm_no", data=values)

	if question.tries:
		return None

	state[QUESTION] = question.model_copy(update={"tries": 1}).model_dump()

	return Turn("say", question.label, question.score, text, say="confirm_again", data=values)


def did_you_mean_answer(
	parts: RouterParts, question: OpenQuestion, text: str, score: Score, caller: Caller
) -> Turn | None:
	"""Yes answers the first sentence. No sends it on as if the asked intent did not match: to the intent that won,
	when a signal asked, else to the agent."""
	said = heard(parts, text, score)

	if said == YES:
		return Turn(
			"answer", question.label, question.score, question.text, question.slots, tuple(question.ranked)
		)

	if said != NO:
		return None

	if question.instead is None:
		return Turn("agent", question.label, question.score, question.text, denied=True)

	instead = parts.config.intents.get(question.instead)
	step = "answer" if decide(instead, question.instead_score, caller) == Route.ANSWER else "agent"

	return Turn(step, question.instead, question.instead_score, question.text, denied=True)


def pending_answer(parts: RouterParts, pending: PendingAsk, text: str) -> Turn:
	"""The sentence gives the slot asked last: the value its pattern finds, else the whole sentence."""
	slot = pending.asked[-1]
	found = parts.config.intents[pending.label].find_slots(text)
	slots = {**pending.slots, **found, slot: found.get(slot, text.strip())}

	return Turn("answer", pending.label, pending.score, text, slots, asked=tuple(pending.asked))
