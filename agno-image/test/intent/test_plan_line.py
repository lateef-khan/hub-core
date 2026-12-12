"""The PLAN line, as the hub program's phone reads it (docs/rust/phone.md): only the reply's last non-empty line
counts, and only when it starts with the plain capital label `PLAN:`."""

import pytest

from hub_agno.intent.plan_line import split_plan


@pytest.mark.parametrize(
	("reply", "split"),
	[
		(
			"Your case is open.\nPLAN: ask if they need more\n\n",
			("Your case is open.", "ask if they need more"),
		),
		("Your case is open.", ("Your case is open.", None)),
		("PLAN: early\nYour case is open.", ("PLAN: early\nYour case is open.", None)),
		("Your case is open.\nPlan: ask", ("Your case is open.\nPlan: ask", None)),
		("Your case is open.\nPLAN:", ("Your case is open.", None)),
	],
)
def test_only_a_last_plan_line_is_the_plan(reply: str, split: tuple[str, str | None]) -> None:
	assert split_plan(reply) == split
