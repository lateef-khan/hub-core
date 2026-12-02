# License: MIT
"""What Apply does with each line of a supplier's PI, from what the PI check wrote on it.

The check (a Supplier Quotation Item's `result`) and the person (its `decision`) share these words with the
PI check (`supplier_pi/rule.py`). A line is:

- taken as it is when the check found nothing to decide: the price matches the price list or is within the
  tolerance. The price is recorded and the PO line points to the PI line; the quantity is not touched;
- accepted when the person chose "Accept": the price and the quantity both go to the PO line;
- added to the PO ("Not on PO" and "Add to PO") or removed from it ("Missing on PI" and "Remove from PO");
- held back ("Ask supplier"): while one line is held back, nothing is applied;
- left open when it needs a decision and has none.
"""

from enum import Enum

from hub_erp.purchasing.types.pi_line import PiLine
from hub_erp.supplier_pi.rule import (
	ACCEPT,
	ADD_TO_PO,
	ASK_SUPPLIER,
	MATCH,
	MISSING_ON_PI,
	NOT_ON_PO,
	PRICE_WITHIN_TOLERANCE,
	REMOVE_FROM_PO,
)

# The checks that need no decision: the ERP's price for the supplier is the PI's, give or take the tolerance.
SELF_ACCEPTED = (MATCH, PRICE_WITHIN_TOLERANCE)


class Action(Enum):
	ASK = "ask"
	TAKE = "take"
	ACCEPT = "accept"
	ADD = "add"
	REMOVE = "remove"
	OPEN = "open"


def decide(line: PiLine) -> Action:
	"""What Apply does with `line`."""
	if line.decision == ASK_SUPPLIER:
		return Action.ASK
	if line.result == NOT_ON_PO:
		return Action.ADD if line.decision == ADD_TO_PO else Action.OPEN
	if line.result == MISSING_ON_PI:
		return Action.REMOVE if line.decision == REMOVE_FROM_PO else Action.OPEN
	if line.decision == ACCEPT:
		return Action.ACCEPT
	return Action.TAKE if line.result in SELF_ACCEPTED else Action.OPEN
