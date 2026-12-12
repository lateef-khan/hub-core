"""Lookups started while the caller speaks (IntentRouter.prefetch, which /intent calls) and their reuse by the turn,
on acme's folder. The rules are the router's design: an ERP lookup starts at once and is kept for one call and one
caller; an LLM lookup starts after QUIET_SECONDS with no new words."""

import asyncio
import copy
from typing import Any

from acme import CASE, OWNER_PHONE, AcmeErp
from test_router import OWNER, SCORES, VOICE, parts, workflow_of

from hub_agno.intent.prefetch import Prefetch
from hub_agno.intent.router import IntentRouter
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent_score import IntentScore
from hub_agno.intent.types.router_parts import RouterParts
from hub_agno.intent.types.score import Score

CASE_STATUS = "acme_custom.orders.case_status"


def early_then_turn(
	router_parts: RouterParts, early: list[tuple[str, Caller]], text: str, state: dict
) -> dict:
	"""Post each early sentence of call-1, then run the turn, on one event loop as the AgentOS does."""
	router = IntentRouter(router_parts)

	async def run() -> dict:
		for words, caller in early:
			await router.prefetch("call-1", words, caller)

		turn = await workflow_of(router_parts).arun(
			input=text, session_id="call-1", session_state=copy.deepcopy(state)
		)

		return turn.content

	return asyncio.run(run())


def test_the_turn_reuses_the_lookup_started_while_the_caller_spoke() -> None:
	erp = AcmeErp()
	owner = Caller(channel="voice", phone=OWNER_PHONE)

	answer = early_then_turn(
		parts(call_method=erp), [("where is my repair", owner)], "where is my repair", OWNER
	)

	assert (answer["prefetched"], answer["data"]["case"]) == (True, CASE["case"])
	assert [method for method, _ in erp.calls] == [CASE_STATUS]


def test_a_lookup_started_for_another_caller_is_never_reused() -> None:
	erp = AcmeErp()
	stranger = Caller(channel="voice", phone="+15559990000")

	answer = early_then_turn(
		parts(call_method=erp), [("where is my repair", stranger)], "where is my repair", OWNER
	)

	assert answer["prefetched"] is False
	assert sorted(args["phone"] for _, args in erp.calls) == [OWNER_PHONE, "+15559990000"]


def test_the_case_check_started_early_is_reused() -> None:
	erp = AcmeErp()
	owner = Caller(channel="voice", phone=OWNER_PHONE)
	text = "check on my repair case 100200-1"

	answer = early_then_turn(parts(call_method=erp), [(text, owner)], text, OWNER)

	assert answer["text"] == "Are you calling about a service case?"
	assert erp.calls == [("acme_custom.orders.is_case", {"value": CASE["case"]})]


def test_the_note_waits_for_quiet_and_only_the_last_words_get_one() -> None:
	written = []

	async def note(words: list[str], department: str) -> str:
		written.append(words)

		return "the early note"

	scores = {**SCORES, "my machine": Score("service_repair", 0.7)}
	router_parts = parts(note=note, classify=scores.__getitem__)
	router = IntentRouter(router_parts)
	voice = Caller(channel="voice")

	async def run() -> dict:
		await router.prefetch("call-1", "my machine", voice)
		await router.prefetch("call-1", "my machine needs a repair", voice)
		await asyncio.sleep(1.2)
		turn = await workflow_of(router_parts).arun(
			input="my machine needs a repair", session_id="call-1", session_state=copy.deepcopy(VOICE)
		)

		return turn.content

	answer = asyncio.run(run())

	assert written == [["my machine needs a repair"]]
	assert answer["data"]["note"] == "the early note"


def test_an_intent_that_never_answers_from_a_template_starts_no_lookup() -> None:
	config = parts().config.model_copy(deep=True)
	config.intents["order_status"].answer_at = None
	config.intents["order_status"].ask_from = None
	erp = AcmeErp()
	router = IntentRouter(parts(config=config, call_method=erp))

	scored = asyncio.run(router.prefetch("call-1", "where is my repair", Caller(phone=OWNER_PHONE)))

	assert scored == IntentScore(intent="order_status", score=0.995, slots={}, prefetching=False)
	assert erp.calls == []


def test_a_lookup_that_failed_is_not_kept() -> None:
	async def run() -> tuple[bool, Any]:
		prefetch = Prefetch()

		async def fails() -> dict:
			raise RuntimeError("down")

		prefetch.start("call-1", Caller(), "order_status", {}, fails)

		return await prefetch.take("call-1", Caller(), "order_status", {})

	assert asyncio.run(run()) == (False, None)
