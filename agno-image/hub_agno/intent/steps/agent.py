"""The agent step: the company's agent answers the turn, with its turn's topics only. It has AGENT_SECONDS: past that
the turn fails, and the channel puts the caller through to a person."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any

from agno.run.base import RunContext

from hub_agno.intent.open_questions import QUESTION
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.open_question import OpenQuestion
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.turn import Turn
from hub_agno.intent.types.turn_answer import TurnAnswer

AGENT_SECONDS = 25.0
DONE = object()


def agent_session(call: str | None) -> str | None:
	"""Return the agent's own session id for a call. Agno keeps each session under its id, so the agent's runs under
	the call's id would overwrite the router's session."""
	return f"{call}/agent" if call else None


def asks(text: str | None) -> bool:
	return (text or "").rstrip().endswith("?")


async def agent_turn(
	parts: RouterParts, turn: Turn, run_context: RunContext, data: dict[str, Any] | None = None
) -> AsyncIterator[str | TurnAnswer]:
	"""Run the agent and stream its words. A transfer in a turn whose words ask the caller something is dropped: the
	question wins. A transfer to a closed department asks the caller first, so the LLM never decides they agreed. A
	turn with no intent whose only answer is a question counts as unclear."""
	state = run_context.session_state if run_context.session_state is not None else {}
	caller = Caller.from_state(state)
	data = {**(data or {}), **({"denied": True} if turn.denied else {})}
	ask = AgentAsk(
		text=turn.text,
		caller=caller,
		transcript=tuple(state.get("transcript") or ()),
		topics=tuple(parts.config.turn_topics(turn.label)),
		session_id=agent_session(run_context.session_id),
	)
	reply = AgentReply(None)

	async for piece in within(parts.agent(ask), AGENT_SECONDS):
		if isinstance(piece, AgentReply):
			reply = piece
		else:
			yield piece

	data |= {"plan": reply.plan} if reply.plan else {}
	data |= {"tools": list(reply.tools)} if reply.tools else {}
	transfer = reply.transfer

	if transfer and asks(reply.text):
		data["transfer_dropped"] = transfer["department"]
		transfer = None

	if transfer and parts.open_now is not None and not await parts.open_now(transfer["department"]):
		question = OpenQuestion(
			kind="transfer",
			label=turn.label,
			score=turn.score,
			text=turn.text,
			department=transfer["department"],
			move=transfer,
		)
		state[QUESTION] = question.model_dump()
		text = parts.templates.render("closed_ask", caller.channel, {**parts.facts, **transfer})

		yield text
		yield TurnAnswer(
			text=text,
			data={**data, "ask": "transfer", "department": transfer["department"]},
			intent=turn.label,
			score=turn.score,
			route="ask",
		)

		return

	if transfer:
		data |= transfer
	elif turn.label == parts.config.fallback_label and not reply.tools and asks(reply.text):
		data["unclear"] = True

	yield TurnAnswer(text=reply.text, data=data, intent=turn.label, score=turn.score, route="agent")


async def within(pieces: AsyncGenerator[Any], seconds: float) -> AsyncIterator[Any]:
	"""Yield the pieces until they end; raise TimeoutError when they take longer than `seconds` in all."""
	loop = asyncio.get_running_loop()
	deadline = loop.time() + seconds

	try:
		while (piece := await wait_next(pieces, deadline - loop.time(), seconds)) is not DONE:
			yield piece
	finally:
		await pieces.aclose()


async def wait_next(pieces: AsyncGenerator[Any], left: float, seconds: float) -> Any:
	try:
		return await asyncio.wait_for(anext(pieces, DONE), max(left, 0))
	except TimeoutError:
		raise TimeoutError(f"the agent took more than {seconds:g} s") from None
