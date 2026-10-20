# License: MIT

import pytest

from hub_erp.purchasing.pi_decisions import Action, decide
from hub_erp.purchasing.types.pi_line import PiLine


def line(result, decision=""):
	return PiLine(
		name="r1",
		item_code="MOTOR-1",
		uom="Nos",
		qty=10,
		rate=11,
		po_qty=10,
		list_rate=10,
		result=result,
		decision=decision,
	)


@pytest.mark.parametrize(
	("result", "decision", "action"),
	[
		# The checks that need no decision are taken as they are.
		("Match", "", Action.TAKE),
		("Price within tolerance", "", Action.TAKE),
		# A line over the tolerance, or with another quantity, waits for the person.
		("Price over tolerance", "", Action.OPEN),
		("Qty differs from the PO", "", Action.OPEN),
		("Price over tolerance", "Accept", Action.ACCEPT),
		("Qty differs from the PO", "Accept", Action.ACCEPT),
		# A line the PO does not have is added or asked about; a PO line the PI does not have is removed or asked about.
		("Not on PO", "Add to PO", Action.ADD),
		("Not on PO", "", Action.OPEN),
		("Missing on PI", "Remove from PO", Action.REMOVE),
		("Missing on PI", "", Action.OPEN),
		# "Ask supplier" holds back any line.
		("Match", "Ask supplier", Action.ASK),
		("Price over tolerance", "Ask supplier", Action.ASK),
		("Not on PO", "Ask supplier", Action.ASK),
		("Missing on PI", "Ask supplier", Action.ASK),
		# A line the check has not seen has nothing to apply.
		("", "", Action.OPEN),
	],
)
def test_each_line_gets_the_action_its_check_and_decision_give(result, decision, action):
	assert decide(line(result, decision)) is action


def test_adding_a_line_is_not_a_way_to_accept_a_missing_one():
	assert decide(line("Missing on PI", "Add to PO")) is Action.OPEN
