"""The intent router as an Agno workflow, run turn by turn as a channel runs it, on the made-up company's folder
(acme/). Each sentence's scores are set here, so the expected route comes from the router's rules, and the expected
words from acme's templates and its fake ERP methods (acme.py)."""

import asyncio
import copy
import time
from typing import Any

from acme import BELT, CASE, FOLDER, INVOICE, OWNER_PHONE, AcmeErp
from agno.db.in_memory import InMemoryDb
from agno.run.agent import RunContentEvent

from hub_agno.intent.notes import plain_note
from hub_agno.intent.prefetch import Prefetch
from hub_agno.intent.router import IntentRouter
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.score import Score

ACME = RouterFolder.read(FOLDER)
SCORES = {
	"where is my case 100200-1": Score("order_status", 0.995),
	"where is my repair": Score("order_status", 0.995),
	"it is garcia": Score("other", 0.5),
	"it is smith": Score("other", 0.5),
	"how much is my invoice": Score("invoice", 0.995),
	"1234567": Score("other", 0.6),
	"nguyen": Score("other", 0.6),
	"how much is a drive belt": Score("parts", 0.995),
	"i need a new drive belt": Score("parts", 0.995),
	"my machine needs a repair": Score("service_repair", 0.97),
	"something is off with it": Score("service_repair", 0.45),
	"can i talk to someone": Score("talk_to_person", 0.96),
	"the weather is nice": Score("other", 0.98),
	"the weather is still nice": Score("other", 0.98),
	"check on my repair status": Score(
		"order_status", 0.8, (("order_status", 0.8), ("service_repair", 0.15))
	),
	"check on my repair case 100200-1": Score("service_repair", 0.97, (("service_repair", 0.97),)),
	"my machine is broken, case 999999-9": Score("service_repair", 0.97, (("service_repair", 0.97),)),
	"yes please": Score("yes", 0.97, (("yes", 0.97), ("other", 0.02))),
	"no thanks": Score("no", 0.95, (("no", 0.95), ("other", 0.03))),
	"what": Score("other", 0.8, (("other", 0.8), ("yes", 0.1))),
}
VOICE = {"caller": {"channel": "voice", "audience": "customer"}}
OWNER = {"caller": {"channel": "voice", "audience": "customer", "phone": OWNER_PHONE}}
CHAT = {"caller": {"channel": "text", "audience": "customer", "queue": "service"}}
ASKS = "What would you like help with?"
CASE_TEXT = f"Your case {CASE['case']} is {CASE['status']}."
REPAIR_TEXT = "I will connect you with our service team now. I am passing on what you told me."


async def no_agent(ask: AgentAsk):
	yield AgentReply(None)


async def open_now(department: str) -> bool:
	return True


async def closed_now(department: str) -> bool:
	return False


def parts(**changes: Any) -> RouterParts:
	"""Acme's router with the scores above, its fake ERP, an agent that says nothing and the plain note; the office
	is open."""
	made = {
		"config": ACME.config,
		"classify": SCORES.__getitem__,
		"templates": ACME.templates,
		"facts": ACME.facts,
		"call_method": AcmeErp(),
		"agent": no_agent,
		"note": plain_note,
		"prefetch": Prefetch(),
		"open_now": open_now,
		"yes_no": SCORES.__getitem__,
	}

	return RouterParts(**{**made, **changes})


def replying(reply: AgentReply, asked: list[AgentAsk] | None = None):
	"""Return an agent that keeps each ask and gives `reply`."""

	async def agent(ask: AgentAsk):
		if asked is not None:
			asked.append(ask)

		yield reply

	return agent


def workflow_of(router_parts: RouterParts):
	"""The router's workflow with the database the AgentOS gives it, so the session lives between turns."""
	workflow = IntentRouter(router_parts).workflow("intent-router")
	workflow.db = InMemoryDb()

	return workflow


def turns(
	router_parts: RouterParts, *sentences: str, state: dict = VOICE, call: str = "call-1"
) -> list[dict]:
	"""Run each sentence as one turn of one call, with the caller the channel sends on every run, and return each
	turn's content."""
	workflow = workflow_of(router_parts)

	async def run() -> list[dict]:
		runs = [
			await workflow.arun(input=text, session_id=call, session_state=copy.deepcopy(state))
			for text in sentences
		]

		return [run.content for run in runs]

	return asyncio.run(run())


def test_a_high_score_answers_from_the_erp_method() -> None:
	(answer,) = turns(parts(), "where is my case 100200-1", state=OWNER)

	assert (answer["route"], answer["text"]) == ("answer", CASE_TEXT)


def test_the_callers_phone_alone_finds_their_case() -> None:
	(answer,) = turns(parts(), "where is my repair", state=OWNER)

	assert answer["data"] == {"found": True, "case": CASE["case"], "status": CASE["status"]}


def test_another_phone_is_asked_the_last_name_then_answered() -> None:
	first, second = turns(parts(), "where is my case 100200-1", "it is garcia")

	assert (first["route"], first["text"]) == (
		"ask",
		"To keep your account safe, what is the last name on the account?",
	)
	assert (second["route"], second["text"]) == ("answer", CASE_TEXT)


def test_a_wrong_last_name_never_reads_the_case() -> None:
	_, second = turns(parts(), "where is my case 100200-1", "it is smith")

	assert (second["data"], second["text"]) == ({"found": False}, "I could not find a case with that number.")


def test_an_invoice_asks_for_its_number_then_the_last_name() -> None:
	answers = turns(parts(), "how much is my invoice", "1234567", "nguyen")

	assert [answer["text"] for answer in answers] == [
		"What is the invoice number?",
		"To keep your account safe, what is the last name on the account?",
		f"Invoice {INVOICE['invoice_no']} was for {INVOICE['total']}.",
	]


def test_a_slot_asked_twice_goes_to_the_agent() -> None:
	async def asks_again(method: str, args: dict[str, Any]) -> dict[str, Any]:
		return {"ask": "invoice_no"}

	_, second = turns(parts(call_method=asks_again), "how much is my invoice", "1234567")

	assert (second["route"], second["data"]) == ("agent", {"asked_twice": "invoice_no"})


def test_a_request_for_a_person_wins_over_an_open_ask() -> None:
	_, second = turns(parts(), "how much is my invoice", "can i talk to someone")

	assert (second["text"], second["data"]["action"]) == ("I will connect you with someone now.", "transfer")


def test_a_method_that_fails_hands_the_turn_to_the_agent() -> None:
	down = AcmeErp(down=("acme_custom.parts.part_price",))

	(answer,) = turns(parts(call_method=down), "how much is a drive belt")

	assert (answer["route"], answer["data"]) == ("agent", {"method_failed": "acme_custom.parts.part_price"})


def test_a_fault_transfers_to_service_with_the_callers_words_as_the_note() -> None:
	(answer,) = turns(parts(), "my machine needs a repair")

	assert answer["text"] == REPAIR_TEXT
	assert answer["data"] == {
		"action": "transfer",
		"department": "service",
		"topic": "service_repair",
		"note": "Caller said: my machine needs a repair",
	}


def test_in_a_chat_the_transfer_says_the_chats_words() -> None:
	(answer,) = turns(parts(), "my machine needs a repair", state=CHAT)

	assert answer["text"] == "I am passing this chat to our service team. They will reply here."


def test_a_request_for_a_person_goes_to_the_department_of_the_topic_named() -> None:
	no_topic = Score("talk_to_person", 0.995, (("talk_to_person", 0.995), ("parts", 0.004)))
	topic = Score("talk_to_person", 0.85, (("talk_to_person", 0.85), ("parts", 0.12)))

	(first,) = turns(parts(classify=lambda text: no_topic), "a person please")
	(second,) = turns(parts(classify=lambda text: topic), "a person about a part")

	assert (first["data"]["department"], first["data"]["topic"]) == ("operator", None)
	assert (second["data"]["department"], second["data"]["topic"]) == ("service", "parts")


def test_with_no_reason_a_request_for_a_person_goes_back_to_the_callers_queue() -> None:
	(answer,) = turns(parts(), "can i talk to someone", state=CHAT)

	assert answer["data"]["department"] == "service"


def test_a_brand_named_earlier_in_the_call_sends_the_transfer_to_its_department() -> None:
	person = Score("talk_to_person", 0.995, (("talk_to_person", 0.85), ("parts", 0.12)))

	_, second = turns(
		parts(classify=lambda text: person), "my zenith machine has a problem", "a person please"
	)

	assert second["data"]["department"] == "zenith"


def test_a_transfer_after_hours_asks_first_and_yes_transfers() -> None:
	first, second = turns(parts(open_now=closed_now), "can i talk to someone", "yes please")

	assert (first["route"], first["text"]) == (
		"ask",
		"Our operator team is closed right now. Would you still like to be transferred?",
	)
	assert first["data"] == {"ask": "transfer", "department": "operator"}
	assert (second["text"], second["data"]["action"]) == ("I will connect you with someone now.", "transfer")
	assert second["data"]["note"] == "Caller said: can i talk to someone"


def test_no_after_hours_does_not_transfer() -> None:
	_, second = turns(parts(open_now=closed_now), "can i talk to someone", "no thanks")

	assert (second["text"], second["data"]) == (
		"Okay. Is there anything else I can help you with?",
		{"said": "confirm_no", "department": "operator"},
	)


def test_an_unclear_answer_after_hours_is_asked_once_more_then_taken_as_a_new_question() -> None:
	_, second, third = turns(parts(open_now=closed_now), "can i talk to someone", "what", "what")

	assert (
		second["text"]
		== "Sorry, I did not catch that. Would you like to be transferred? Please say yes or no."
	)
	assert third["route"] == "agent"


def test_a_middle_score_asks_did_you_mean_and_yes_runs_the_lookup() -> None:
	first, second = turns(parts(), "check on my repair status", "yes please", state=OWNER)

	assert (first["route"], first["text"]) == ("ask", "Are you calling about a service case?")
	assert (second["route"], second["data"]["case"]) == ("answer", CASE["case"])


def test_did_you_mean_in_a_chat_uses_the_chats_words() -> None:
	(answer,) = turns(parts(), "check on my repair status", state=CHAT)

	assert answer["text"] == "Is your message about a service case?"


def test_no_to_did_you_mean_sends_the_first_sentence_to_the_agent() -> None:
	asked: list[AgentAsk] = []

	_, second = turns(
		parts(agent=replying(AgentReply(None), asked)), "check on my repair status", "no thanks", state=OWNER
	)

	assert (second["route"], second["data"]) == ("agent", {"denied": True})
	assert [ask.text for ask in asked] == ["check on my repair status"]


def test_other_words_after_did_you_mean_are_a_new_question() -> None:
	_, second = turns(parts(), "check on my repair status", "i need a new drive belt", state=OWNER)

	assert (second["intent"], second["text"]) == (
		"parts",
		f"The {BELT['part']}, part number {BELT['part_no']}, is {BELT['price']}.",
	)


def test_a_real_case_number_in_a_fault_sentence_asks_about_the_case() -> None:
	first, second = turns(parts(), "check on my repair case 100200-1", "yes please", state=OWNER)

	assert first["text"] == "Are you calling about a service case?"
	assert (second["route"], second["data"]["case"]) == ("answer", CASE["case"])


def test_no_to_the_case_goes_on_with_the_fault() -> None:
	_, second = turns(parts(), "check on my repair case 100200-1", "no thanks", state=OWNER)

	assert (second["intent"], second["data"]["department"]) == ("service_repair", "service")


def test_a_number_the_check_does_not_find_never_asks_about_a_case() -> None:
	(answer,) = turns(parts(), "my machine is broken, case 999999-9", state=OWNER)

	assert (answer["route"], answer["data"]["department"]) == ("answer", "service")


def test_a_low_score_goes_to_the_agent_with_the_intents_topics() -> None:
	asked: list[AgentAsk] = []

	(answer,) = turns(parts(agent=replying(AgentReply(ASKS), asked)), "something is off with it")

	assert (answer["route"], answer["text"]) == ("agent", ASKS)
	assert asked[0].topics == ("calls", "service")


def test_a_turn_with_no_intent_gets_the_fallback_topics_and_its_own_session() -> None:
	asked: list[AgentAsk] = []

	turns(parts(agent=replying(AgentReply(ASKS), asked)), "the weather is nice", call="call-7")

	assert (asked[0].topics, asked[0].session_id) == (("calls", "service", "orders"), "call-7/agent")


def test_the_agent_hears_the_call_so_far() -> None:
	asked: list[AgentAsk] = []

	turns(parts(agent=replying(AgentReply(ASKS), asked)), "how much is a drive belt", "the weather is nice")

	assert asked[0].transcript == (
		"Caller: how much is a drive belt",
		f"You: The {BELT['part']}, part number {BELT['part_no']}, is {BELT['price']}.",
	)


def test_a_plan_line_goes_apart_from_the_words() -> None:
	reply = AgentReply("Which machine is it?", "Then transfer to service.")

	(answer,) = turns(parts(agent=replying(reply)), "the weather is nice")

	assert (answer["text"], answer["data"]["plan"]) == ("Which machine is it?", "Then transfer to service.")


def test_a_question_wins_over_a_transfer_in_the_same_turn() -> None:
	move = {"action": "transfer", "department": "operator", "note": "Unclear."}

	(answer,) = turns(parts(agent=replying(AgentReply(ASKS, transfer=move))), "the weather is nice")

	assert (answer["text"], answer["data"]) == (ASKS, {"transfer_dropped": "operator", "unclear": True})


def test_the_agents_transfer_goes_through() -> None:
	move = {"action": "transfer", "department": "service", "note": "The belt slips."}
	reply = AgentReply("I am connecting you now.", transfer=move, tools=("transfer",))

	(answer,) = turns(parts(agent=replying(reply)), "the weather is nice")

	assert answer["data"] == {"tools": ["transfer"], **move}


def test_after_hours_the_router_asks_before_the_agents_transfer() -> None:
	move = {"action": "transfer", "department": "service", "note": "Caller cannot say what is wrong."}
	agent = replying(AgentReply(None, transfer=move))

	first, second = turns(parts(agent=agent, open_now=closed_now), "the weather is nice", "yes please")

	assert first["text"] == "Our service team is closed right now. Would you still like to be transferred?"
	assert first["data"] == {"ask": "transfer", "department": "service"}
	assert (second["text"], second["data"]["action"], second["data"]["note"]) == (
		"I will connect you with our service team now.",
		"transfer",
		"Caller cannot say what is wrong.",
	)


def test_an_unclear_call_goes_to_the_callers_queue_after_one_question() -> None:
	asked: list[AgentAsk] = []

	first, second = turns(
		parts(agent=replying(AgentReply(ASKS), asked)),
		"the weather is nice",
		"the weather is still nice",
		state=CHAT,
	)

	assert (first["text"], first["no_match"]) == (ASKS, 1)
	assert len(asked) == 1
	assert second["text"] == "I could not tell what you need. I will connect you with our service team."
	assert (second["data"]["department"], second["data"]["note"]) == (
		"service",
		"Caller said: the weather is nice / the weather is still nice",
	)


def test_with_no_queue_an_unclear_call_goes_to_transfer_default() -> None:
	_, second = turns(
		parts(agent=replying(AgentReply(ASKS))), "the weather is nice", "the weather is still nice"
	)

	assert second["data"]["department"] == "operator"


def test_a_question_after_a_lookup_is_not_unclear() -> None:
	asked: list[AgentAsk] = []
	agent = replying(AgentReply(ASKS, tools=("call_method",)), asked)

	turns(parts(agent=agent), "the weather is nice", "the weather is still nice")

	assert len(asked) == 2


def test_an_intent_in_between_starts_the_count_again() -> None:
	asked: list[AgentAsk] = []

	turns(
		parts(agent=replying(AgentReply(ASKS), asked)),
		"the weather is nice",
		"how much is a drive belt",
		"the weather is still nice",
	)

	assert len(asked) == 2


def test_after_hours_an_unclear_call_asks_before_the_queue() -> None:
	_, closed, transferred = turns(
		parts(agent=replying(AgentReply(ASKS)), open_now=closed_now),
		"the weather is nice",
		"the weather is still nice",
		"yes please",
	)

	assert closed["text"] == "Our operator team is closed right now. Would you still like to be transferred?"
	assert closed["data"] == {"said": "no_match_transfer", "ask": "transfer", "department": "operator"}
	assert (transferred["data"]["department"], transferred["data"]["note"]) == (
		"operator",
		"Caller said: the weather is nice / the weather is still nice",
	)


def test_a_two_turn_chat_after_hours() -> None:
	first, second = turns(parts(open_now=closed_now), "my machine needs a repair", "yes please", state=CHAT)

	assert first["text"] == "Our service team is closed right now. Would you still like to be transferred?"
	assert second["text"] == "I am passing this chat to our service team. They will reply here."
	assert second["data"]["note"] == "Caller said: my machine needs a repair"


def test_an_intent_that_never_answers_from_a_template_goes_to_the_agent() -> None:
	config = ACME.config.model_copy(deep=True)
	config.intents["parts"].answer_at = None
	config.intents["parts"].ask_from = None
	erp = AcmeErp()

	(answer,) = turns(parts(config=config, call_method=erp), "how much is a drive belt")

	assert (answer["route"], erp.calls) == ("agent", [])


def failed_steps(router_parts: RouterParts) -> list[tuple[str, bool, str]]:
	"""Run one turn and return the router's steps as (name, success, error). Agno ends the run COMPLETED with a
	failed step inside the Router; Hub Core's clients fail the call on it (docs/agno/erp-client.md)."""
	run = asyncio.run(
		workflow_of(router_parts).arun(
			input="the weather is nice", session_id="call-1", session_state=copy.deepcopy(VOICE)
		)
	)
	(router_step,) = run.step_results

	return [(step.step_name, step.success, step.error) for step in router_step.steps]


def test_a_failed_step_fails_the_run_and_is_never_run_again() -> None:
	runs = []

	async def broken(ask: AgentAsk):
		runs.append(ask.text)
		raise RuntimeError("model down")
		yield

	steps = failed_steps(parts(agent=broken))

	assert (steps, runs) == ([("agent", False, "model down")], ["the weather is nice"])


def test_an_agent_past_its_time_limit_fails_the_turn(monkeypatch: Any) -> None:
	monkeypatch.setattr("hub_agno.intent.steps.agent.AGENT_SECONDS", 0.2)

	async def slow(ask: AgentAsk):
		await asyncio.sleep(2)
		yield AgentReply("Too late.")

	started = time.perf_counter()
	steps = failed_steps(parts(agent=slow))

	assert time.perf_counter() - started < 1.5
	assert steps == [("agent", False, "the agent took more than 0.2 s")]


def streamed(router_parts: RouterParts, text: str) -> list[tuple[str, float]]:
	"""Run one turn with its events and return each piece of words with the seconds it came at."""
	workflow = workflow_of(router_parts)

	async def run() -> list[tuple[str, float]]:
		started, heard = time.perf_counter(), []

		async for event in workflow.arun(
			input=text,
			session_id="call-1",
			session_state=copy.deepcopy(VOICE),
			stream=True,
			stream_events=True,
		):
			if isinstance(event, RunContentEvent):
				heard.append((event.content, time.perf_counter() - started))

		return heard

	return asyncio.run(run())


def test_the_agents_words_stream_as_they_come() -> None:
	async def agent(ask: AgentAsk):
		yield "Let me check that. "
		yield "Which machine is it?"
		yield AgentReply("Which machine is it?")

	heard = streamed(parts(agent=agent), "the weather is nice")

	assert [words for words, _ in heard] == ["Let me check that. ", "Which machine is it?"]


async def slow_note(words: list[str], department: str) -> str:
	await asyncio.sleep(1)

	return "a note"


def test_a_transfer_says_its_words_before_the_note_is_written() -> None:
	((words, at),) = streamed(parts(note=slow_note), "my machine needs a repair")

	assert words == REPAIR_TEXT
	assert at < 0.5


def test_two_calls_run_side_by_side() -> None:
	workflow = workflow_of(parts(note=slow_note))

	async def both() -> None:
		await asyncio.gather(
			*(
				workflow.arun(
					input="my machine needs a repair", session_id=call, session_state=copy.deepcopy(VOICE)
				)
				for call in ("call-a", "call-b")
			)
		)

	started = time.perf_counter()
	asyncio.run(both())

	assert time.perf_counter() - started < 1.8
