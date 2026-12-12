"""The shapes of a router folder and of the caller. Hub Core owns them, so an unknown key is refused."""

import pytest
from pydantic import ValidationError

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.intent_config import IntentConfig
from hub_agno.intent.types.office_hours import OfficeHours


def test_the_caller_comes_from_the_runs_state_with_its_queue() -> None:
	state = {
		"caller": {"channel": "voice", "phone": "+15550001111", "queue": "service", "roles": ["Stock User"]}
	}

	assert Caller.from_state(state) == Caller(
		channel="voice", audience="customer", roles=("Stock User",), phone="+15550001111", queue="service"
	)
	assert Caller.from_state(None) == Caller(channel="text", audience="customer")


def test_a_caller_with_an_unknown_key_is_refused() -> None:
	with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
		Caller.from_state({"caller": {"phone": "+15550001111", "line": "sole"}})


def test_a_slot_is_a_bare_regex_or_a_regex_with_a_check() -> None:
	intent = Intent(
		slots={"order_no": r"\b(\d{6}-\d)\b", "invoice_no": {"pattern": r"(\d{7})", "check": "a.b.c"}}
	)

	assert intent.find_slots("case 100200-1, invoice 1234567") == {
		"order_no": "100200-1",
		"invoice_no": "1234567",
	}
	assert intent.slots["invoice_no"].check == "a.b.c"


@pytest.mark.parametrize(
	("pattern", "error"),
	[(r"\d{6}", "has 0 groups; a slot's regex has exactly one"), (r"(\d", "is not a regex")],
)
def test_a_slot_regex_needs_exactly_one_group(pattern: str, error: str) -> None:
	with pytest.raises(ValidationError, match=error):
		Intent(slots={"order_no": pattern})


def test_an_argument_from_nowhere_and_an_unknown_key_are_refused() -> None:
	with pytest.raises(ValidationError, match="'order_no' is not slot.<name>, caller.phone or text"):
		Intent(args={"number": "order_no"})

	with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
		Intent.model_validate({"answer_after": 0.9})


def test_an_unknown_topic_is_refused() -> None:
	with pytest.raises(
		ValidationError, match="intent parts names the topic 'nope'; the topics are \\['service'\\]"
	):
		IntentConfig.model_validate(
			{"topics": {"service": {"docs": ["service"]}}, "intents": {"parts": {"topics": ["nope"]}}}
		)


def test_an_unknown_tool_and_time_zone_are_refused() -> None:
	with pytest.raises(ValidationError, match="Input should be 'search' or 'transfer'"):
		IntentConfig.model_validate({"topics": {"calls": {"docs": [], "tools": ["end_call"]}}, "intents": {}})

	with pytest.raises(ValidationError, match="'America/Nowhere' is not a time zone"):
		OfficeHours(time_zone="America/Nowhere", week={}, closed=[])


def test_a_turn_gets_the_always_topics_then_its_intents_else_the_fallback() -> None:
	config = IntentConfig.model_validate(
		{
			"topics": {name: {"docs": []} for name in ("orders", "calls", "service")}
			| {"calls": {"docs": [], "always": True}},
			"fallback_topics": ["service", "orders"],
			"intents": {"order_status": {"topics": ["orders"]}, "sales": {}},
		}
	)

	assert config.turn_topics("order_status") == ["calls", "orders"]
	assert config.turn_topics("sales") == ["calls", "service", "orders"]
	assert config.turn_topics("other") == ["calls", "service", "orders"]
