"""The say step: a question or a short reply from a template, with no method and no LLM. An unclear call past
`no_match_limit` goes to a person: the caller's queue, else `transfer_default`, with a note."""

from collections.abc import AsyncIterator

from agno.run.base import RunContext

from hub_agno.intent.lookups import note_for
from hub_agno.intent.open_questions import QUESTION
from hub_agno.intent.transfer import fallback
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.open_question import OpenQuestion
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.turn import Turn
from hub_agno.intent.types.turn_answer import TurnAnswer

QUESTIONS = ("did_you_mean", "confirm_again")


async def say_turn(
	parts: RouterParts, turn: Turn, run_context: RunContext
) -> AsyncIterator[str | TurnAnswer]:
	state = run_context.session_state if run_context.session_state is not None else {}
	caller = Caller.from_state(state)

	if turn.say == "no_match_transfer":
		async for piece in no_match_transfer(parts, turn, run_context, state, caller):
			yield piece

		return

	values = {**parts.facts, **turn.data}

	if turn.say == "did_you_mean":
		values["topic"] = parts.config.intents[turn.label].topic

	yield TurnAnswer(
		text=parts.templates.render(turn.say, caller.channel, values),
		data={"said": turn.say, **turn.data},
		intent=turn.label,
		score=turn.score,
		route="ask" if turn.say in QUESTIONS else "answer",
	)


async def no_match_transfer(
	parts: RouterParts, turn: Turn, run_context: RunContext, state: dict, caller: Caller
) -> AsyncIterator[str | TurnAnswer]:
	"""Say the words at once, then write the note. When the department is closed, ask first and keep the transfer
	for a yes."""
	department = fallback(parts.config, caller)
	closed = parts.open_now is not None and not await parts.open_now(department)
	values = {**parts.facts, "department": department}
	text = parts.templates.render("closed_ask" if closed else turn.say, caller.channel, values)

	yield text

	words = list(state.get("history") or [turn.text])
	note = await note_for(parts, run_context.session_id, caller, words, department)
	move = {"action": "transfer", "department": department, "note": note}

	if closed:
		question = OpenQuestion(
			kind="transfer",
			label=turn.label,
			score=turn.score,
			text=turn.text,
			department=department,
			move=move,
		)
		state[QUESTION] = question.model_dump()

		yield TurnAnswer(
			text=text,
			data={"said": turn.say, "ask": "transfer", "department": department},
			intent=turn.label,
			score=turn.score,
			route="ask",
		)

		return

	yield TurnAnswer(
		text=text, data={"said": turn.say, **move}, intent=turn.label, score=turn.score, route="answer"
	)
