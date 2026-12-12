"""The intent router as an Agno workflow: one Router step, whose selector scores the sentence, and the steps that
answer it (a template, a question, or the agent).

The run's session id is the call or the chat. The channel sends `session_state = {"caller": {...}}` on every run; the
session keeps the open question and the call so far between sentences.
"""

from agno.run.base import RunContext
from agno.workflow import Router, StepInput, Workflow
from agno.workflow.step import Step

from hub_agno.intent.lookups import (
	NOTE,
	check,
	check_name,
	lookup_values,
	method_args,
	note_values,
	other_checks,
)
from hub_agno.intent.selector import pick
from hub_agno.intent.steps.agent import agent_turn
from hub_agno.intent.steps.answer import answer_turn
from hub_agno.intent.steps.say import say_turn
from hub_agno.intent.streaming import streamed_step
from hub_agno.intent.transfer import transfer_to
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent_score import IntentScore
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.turn import Turn

QUIET_SECONDS = 1.0


class IntentRouter:
	def __init__(self, parts: RouterParts) -> None:
		self.parts = parts
		self.turns: dict[str, Turn] = {}
		self.steps = {
			"answer": streamed_step("answer", answer_turn, parts, self.turns),
			"say": streamed_step("say", say_turn, parts, self.turns),
			"agent": streamed_step("agent", agent_turn, parts, self.turns),
		}

	def workflow(self, name: str) -> Workflow:
		"""Return the router as the workflow `name`. It has no database: the AgentOS gives it its own. Its one step is
		a Router whose selector is this router's `select`, which `router_of` reads back."""
		return Workflow(
			id=name,
			name=name,
			steps=[Router(name="intent", choices=list(self.steps.values()), selector=self.select)],
		)

	async def select(self, step_input: StepInput, run_context: RunContext) -> list[Step]:
		"""Pick the step that answers the run's sentence, and keep the turn for it under the run's id."""
		state = run_context.session_state if run_context.session_state is not None else {}
		turn = await pick(self.parts, step_input.get_input_as_string() or "", state, run_context.session_id)
		self.turns[run_context.run_id] = turn

		return [self.steps[turn.step]]

	async def prefetch(self, call: str, text: str, caller: Caller) -> IntentScore:
		"""Score the words so far and start the lookups the turn may need: at the intent's prefetch_at, its method and
		a transfer's note, and the checks of other intents' signal slots. Return what the words scored."""
		parts = self.parts
		score = parts.classify(text)
		intent = parts.config.intents.get(score.label)
		slots = intent.find_slots(text) if intent is not None else {}
		started = False

		if intent is not None and intent.answer_at is not None and intent.is_for(caller):
			if intent.call and score.score >= intent.prefetch_at:
				args = method_args(intent, slots, caller, text)
				started = parts.prefetch.start(
					call,
					caller,
					score.label,
					lookup_values(intent, slots, text),
					lambda: parts.call_method(intent.call, args),
				)

			if intent.transfer and score.score >= intent.prefetch_at:
				department = transfer_to(parts.config, score.label, score.ranked, text, caller)["department"]
				started |= parts.prefetch.start(
					call,
					caller,
					NOTE,
					note_values([text], department),
					lambda: parts.note([text], department),
					quiet=QUIET_SECONDS,
				)

		for label, slot, value, method in other_checks(parts, text, score.label):
			parts.prefetch.start(
				call,
				caller,
				check_name(label, slot),
				{"value": value},
				lambda method=method, value=value: check(parts, method, value),
			)

		return IntentScore(intent=score.label, score=score.score, slots=slots, prefetching=started)
