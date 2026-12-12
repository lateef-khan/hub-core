"""The company's agent (hub_agno/intent/company_agent.py) on acme's folder and a fake model that streams
(fake_stream_model.py): what the caller hears, what the model is offered, and what the tools do."""

import asyncio
import json
from typing import Any

import jsonschema
from acme import OWNER_PHONE, AcmeErp
from fake_stream_model import Response, fake_stream_model
from test_router import ACME

from hub_agno.intent.company_agent import CompanyAgent, is_filler
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.caller import Caller

SERVICE = ("calls", "service")
PART_PRICE = "acme_custom.parts.part_price"
VOICE = Caller(channel="voice", phone=OWNER_PHONE)


def ask_agent(
	*responses: Response,
	caller: Caller = VOICE,
	topics: tuple[str, ...] = SERVICE,
	erp: AcmeErp | None = None,
) -> tuple[list[str | AgentReply], list[dict]]:
	"""Run one turn of the agent and return what it yielded and the requests the model got."""
	with fake_stream_model(*responses) as (model, requests):
		agent = CompanyAgent(ACME, model, erp or AcmeErp(), None)
		ask = AgentAsk(
			text="how much is a belt", caller=caller, transcript=(), topics=topics, session_id="c/agent"
		)

		async def run() -> list[str | AgentReply]:
			return [piece async for piece in agent(ask)]

		return asyncio.run(run()), requests


def test_the_caller_hears_the_filler_before_a_tool_and_the_last_words_without_the_plan() -> None:
	lookup = ("call_method", {"method": PART_PRICE, "args": {"part": "drive belt"}})

	pieces, _ = ask_agent(
		["Let me ", "check that.", lookup], ["The belt is $89.00.\nPLAN: Offer to order it."]
	)

	assert pieces == [
		"Let me check that. ",
		"The belt is $89.00.",
		AgentReply("The belt is $89.00.", "Offer to order it.", None, ("call_method",)),
	]


def test_words_before_a_tool_that_ask_something_are_never_said() -> None:
	lookup = ("call_method", {"method": PART_PRICE, "args": {"part": "drive belt"}})

	pieces, _ = ask_agent(["Which belt do you need?", lookup], ["The belt is $89.00."])

	assert pieces[:-1] == ["The belt is $89.00."]


def test_a_chat_hears_no_filler() -> None:
	lookup = ("call_method", {"method": PART_PRICE, "args": {"part": "drive belt"}})

	pieces, _ = ask_agent(
		["Let me check that.", lookup], ["The belt is $89.00."], caller=Caller(channel="text")
	)

	assert pieces[:-1] == ["The belt is $89.00."]


def test_call_method_fills_the_callers_phone_and_answers_the_methods_json() -> None:
	erp = AcmeErp()
	lookup = ("call_method", {"method": "acme_custom.orders.case_status", "args": {"number": "100200-1"}})

	_, requests = ask_agent(
		[lookup], ["Your case is waiting for parts."], topics=("calls", "orders"), erp=erp
	)

	assert erp.calls == [("acme_custom.orders.case_status", {"number": "100200-1", "phone": OWNER_PHONE})]
	assert json.loads(requests[1]["messages"][-1]["content"])["status"] == "waiting for parts"


def test_the_model_can_send_plain_values_to_call_method() -> None:
	_, requests = ask_agent(["Hello."])
	(schema,) = [
		tool["function"]["parameters"]
		for tool in requests[0]["tools"]
		if tool["function"]["name"] == "call_method"
	]

	jsonschema.validate(
		{"method": PART_PRICE, "args": {"part": "belt", "qty": 2, "rush": True, "note": None}}, schema
	)


def test_the_transfer_tool_sets_the_transfer_and_the_operator_means_the_callers_queue() -> None:
	move = ("transfer", {"department": "operator", "note": "Wants a belt."})
	caller = Caller(channel="voice", queue="service")

	pieces, _ = ask_agent([move], ["I am connecting you now."], caller=caller)

	assert pieces[-1] == AgentReply(
		"I am connecting you now.",
		None,
		{"action": "transfer", "department": "service", "note": "Wants a belt."},
		("transfer",),
	)


def test_a_turn_gets_its_topics_tools_docs_and_the_channels_rules() -> None:
	_, requests = ask_agent(["Hello."])
	prompt = requests[0]["messages"][0]["content"]

	assert sorted(tool["function"]["name"] for tool in requests[0]["tools"]) == ["call_method", "transfer"]
	assert [line for line in prompt.splitlines() if line.startswith("=== DOC")] == [
		"=== DOC calls ===",
		"=== DOC calls/unclear ===",
		"=== DOC service/fault ===",
		"=== DOC service ===",
	]
	assert (ACME.channels["voice"].strip() in prompt, ACME.prompt.strip() in prompt) == (True, True)


def test_a_failed_model_fails_the_turn() -> None:
	with fake_stream_model() as (model, _):
		agent = CompanyAgent(ACME, model, AcmeErp(), None)
		ask = AgentAsk(text="hello", caller=VOICE, transcript=(), topics=SERVICE, session_id=None)

		async def run() -> list[Any]:
			return [piece async for piece in agent(ask)]

		try:
			asyncio.run(run())
		except RuntimeError as error:
			failed = str(error)

	assert failed.startswith("the agent's run failed")


def test_a_filler_is_one_short_sentence_that_asks_nothing() -> None:
	assert [
		is_filler(words)
		for words in (
			"Let me check that for you.",
			"Is this about your treadmill?",
			"Let me check. Then I will tell you.",
			"",
			"PLAN: transfer",
			"Let me look that up in our records and the service manuals for this machine.",
		)
	] == [True, False, False, False, False, False]
