"""A router step as Agno runs it on the AgentOS: an async step that streams the words the caller may hear as they
come, as Agno RunContent events, then gives the turn's answer. An async step keeps one call's turn from holding every
other call on the AgentOS's event loop.

Each step runs once: Agno would run a failed step again, asking the LLM and the ERP twice. A step that raises is a
failed step, and a failed step fails the call (docs/agno/erp-client.md).
"""

import time
from collections.abc import AsyncIterator, Callable

from agno.run.agent import RunContentEvent
from agno.run.base import RunContext
from agno.workflow import HumanReview, Step, StepInput, StepOutput

from hub_agno.intent.selector import HISTORY
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.turn import Turn
from hub_agno.intent.types.turn_answer import TurnAnswer
from hub_agno.intent.types.turn_record import TurnRecord

Work = Callable[[RouterParts, Turn, RunContext], AsyncIterator[str | TurnAnswer]]


def streamed_step(name: str, work: Work, parts: RouterParts, turns: dict[str, Turn], router: str) -> Step:
	"""Return the step `name` of the workflow `router`. It answers the turn the selector kept in `turns` under the
	run's id, and reports the turn, or its failure, to `parts.telemetry`."""

	async def run(
		step_input: StepInput, run_context: RunContext
	) -> AsyncIterator[RunContentEvent | StepOutput]:
		started = time.perf_counter()
		span = parts.telemetry.start()
		turn = turns.pop(run_context.run_id)
		caller = Caller.from_state(run_context.session_state)
		first_turn = not (run_context.session_state or {}).get("transcript")
		first_words = None
		answer = None

		try:
			async for piece in work(parts, turn, run_context):
				if isinstance(piece, TurnAnswer):
					answer = piece
					continue

				first_words = first_words if first_words is not None else time.perf_counter() - started

				yield RunContentEvent(content=piece)
		except Exception as error:
			failure = TurnRecord.failed(
				router, caller, turn, error, first_turn, first_words, time.perf_counter() - started
			)
			parts.telemetry.finish(span, failure)

			raise

		total = time.perf_counter() - started
		first_words = first_words if first_words is not None else total
		answer.seconds = {"first_words": round(first_words, 3), "total": round(total, 3)}
		answer = recorded(run_context, step_input.get_input_as_string() or "", answer)
		parts.telemetry.finish(span, TurnRecord.finished(router, caller, answer, first_turn))

		yield StepOutput(content=answer.model_dump())

	run.__name__ = name

	return Step(name=name, executor=run, max_retries=0, human_review=HumanReview(on_error="fail"))


def recorded(run_context: RunContext, text: str, answer: TurnAnswer) -> TurnAnswer:
	"""Keep the call so far in the session's `transcript` for the agent, and count unclear turns in a row."""
	state = run_context.session_state if run_context.session_state is not None else {}
	state["no_match"] = state.get("no_match", 0) + 1 if answer.data.get("unclear") else 0
	said = [f"You: {answer.text}"] if answer.text else []
	state["transcript"] = [*(state.get("transcript") or []), f"Caller: {text}", *said][-2 * HISTORY :]
	answer.no_match = state["no_match"]

	return answer
