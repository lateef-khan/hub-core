"""The answer step: the intent's ERP method, or the lookup started while the caller spoke, fills its template. No
LLM writes the words. A method that fails, or asks for the same slot twice, hands the turn to the agent."""

from collections.abc import AsyncIterator

from agno.run.base import RunContext

from hub_agno.intent.lookups import lookup_values, method_args, note_for
from hub_agno.intent.open_questions import PENDING, QUESTION
from hub_agno.intent.steps.agent import agent_turn
from hub_agno.intent.transfer import transfer_to
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.method_error import MethodError
from hub_agno.intent.types.open_question import OpenQuestion
from hub_agno.intent.types.pending_ask import PendingAsk
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.turn import Turn
from hub_agno.intent.types.turn_answer import TurnAnswer


async def answer_turn(
	parts: RouterParts, turn: Turn, run_context: RunContext
) -> AsyncIterator[str | TurnAnswer]:
	state = run_context.session_state if run_context.session_state is not None else {}
	caller = Caller.from_state(state)
	intent = parts.config.intents[turn.label]
	kept, data = False, {}

	if intent.call:
		values = lookup_values(intent, turn.slots, turn.text)
		kept, data = await parts.prefetch.take(run_context.session_id, caller, turn.label, values)

	if intent.call and not kept:
		try:
			data = await parts.call_method(intent.call, method_args(intent, turn.slots, caller, turn.text))
		except MethodError:
			async for piece in agent_turn(parts, turn, run_context, {"method_failed": intent.call}):
				yield piece

			return

	values = {**parts.facts, **turn.slots, **data}

	if (slot := data.get("ask")) and slot in turn.asked:
		async for piece in agent_turn(parts, turn, run_context, {"asked_twice": slot}):
			yield piece

		return

	if slot:
		pending = PendingAsk(label=turn.label, score=turn.score, slots=turn.slots, asked=[*turn.asked, slot])
		state[PENDING] = pending.model_dump()
		text = parts.templates.render(f"ask_{slot}", caller.channel, values)

		yield TurnAnswer(text=text, data={"ask": slot}, intent=turn.label, score=turn.score, route="ask")

		return

	if not intent.transfer:
		text = parts.templates.render(turn.label, caller.channel, values)

		yield TurnAnswer(
			text=text, data=data, intent=turn.label, score=turn.score, route="answer", prefetched=kept
		)

		return

	history = list(state.get("history") or [turn.text])
	words = history[:-1] if turn.confirmed and len(history) > 1 else history
	transfer = transfer_to(parts.config, turn.label, turn.ranked, " ".join(words), caller)
	values |= transfer

	if not turn.confirmed and parts.open_now is not None and not await parts.open_now(transfer["department"]):
		question = OpenQuestion(
			kind="transfer",
			label=turn.label,
			score=turn.score,
			text=turn.text,
			slots=turn.slots,
			ranked=list(turn.ranked),
			department=transfer["department"],
		)
		state[QUESTION] = question.model_dump()
		text = parts.templates.render("closed_ask", caller.channel, values)
		data = {"ask": "transfer", "department": transfer["department"]}

		yield TurnAnswer(text=text, data=data, intent=turn.label, score=turn.score, route="ask")

		return

	text = parts.templates.render(turn.label, caller.channel, values)

	yield text

	note = await note_for(parts, run_context.session_id, caller, words, transfer["department"])

	yield TurnAnswer(
		text=text,
		data={**data, **transfer, "note": note},
		intent=turn.label,
		score=turn.score,
		route="answer",
		prefetched=kept,
	)
