"""The routing rule, from the router's design: answer from the template only at or above answer_at and only for a
caller the intent is for; from ask_from up to answer_at, ask "did you mean" first; anything else goes to the agent."""

import pytest

from hub_agno.intent.decide import decide
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.route import Route

CUSTOMER = Caller()
STAFF = Caller(audience="staff", roles=("Stock User",))


@pytest.mark.parametrize(
	("score", "route"),
	[
		(0.95, Route.ANSWER),
		(0.9, Route.ANSWER),
		(0.7, Route.CONFIRM),
		(0.5, Route.CONFIRM),
		(0.49, Route.AGENT),
	],
)
def test_the_score_picks_answer_confirm_or_agent(score: float, route: Route) -> None:
	assert decide(Intent(answer_at=0.9, ask_from=0.5), score, CUSTOMER) == route


def test_with_no_ask_from_a_score_under_answer_at_goes_to_the_agent() -> None:
	assert decide(Intent(answer_at=0.9), 0.89, CUSTOMER) == Route.AGENT


def test_no_intent_and_an_intent_that_never_answers_go_to_the_agent() -> None:
	assert decide(None, 1.0, CUSTOMER) == Route.AGENT
	assert decide(Intent(answer_at=None), 1.0, CUSTOMER) == Route.AGENT


@pytest.mark.parametrize(
	("intent", "caller", "route"),
	[
		(Intent(audience="customer"), STAFF, Route.AGENT),
		(Intent(audience="staff"), CUSTOMER, Route.AGENT),
		(Intent(audience="staff", roles=["Accounts User"]), STAFF, Route.AGENT),
		(Intent(audience="staff", roles=["Accounts User", "Stock User"]), STAFF, Route.ANSWER),
		(Intent(audience="any"), STAFF, Route.ANSWER),
	],
)
def test_only_the_intents_callers_get_its_template(intent: Intent, caller: Caller, route: Route) -> None:
	assert decide(intent, 1.0, caller) == route
