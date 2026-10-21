# License: MIT
"""The rules of an RMA: what a line needs, when it is done, and the status of the whole RMA.

Plain functions with no Frappe in them, so the code that fills an RMA (`events.py`, `actions.py`) and the tests
use the same rule. A line is any object with `outcome`, `receive_unit` (from its RMA Type), `received_on`,
`credit_note`, `returned_on` and `warranty_claim_closed`.
"""

from collections.abc import Iterable

REFUND = "Refund"
REPLACE = "Replace"
REPAIR = "Repair"
RETURN = "Return"
# The unit stays the customer's, so it is never put into stock (no ERPNext field says who owns stock).
CUSTOMER_KEPT = (REPAIR, RETURN)

DRAFT = "Draft"
AUTHORIZED = "Authorized"
PARTLY_RECEIVED = "Partly Received"
RECEIVED = "Received"
COMPLETED = "Completed"
CANCELLED = "Cancelled"


def needs_receipt(line) -> bool:
	"""A unit sent in for a repair or sent back as it is comes to us. A refund or a replacement takes the unit
	in only when its type says so."""
	return line.outcome in CUSTOMER_KEPT or bool(line.receive_unit)


def is_received(line) -> bool:
	return bool(line.received_on)


def is_done(line) -> bool:
	"""Refund: the credit note is submitted. Replace: the replacement went out. Repair: the claim is Closed and
	the unit went back. Return: the unit went back."""
	if line.outcome == REFUND:
		return bool(line.credit_note)
	if line.outcome == REPAIR:
		return bool(line.returned_on) and bool(line.warranty_claim_closed)
	return bool(line.returned_on)


def status_of(docstatus: int, lines: Iterable) -> str:
	"""Draft until it is submitted. Then Authorized, Partly Received while some units are still to come in, Received
	when none are, and Completed when every line is done."""
	if docstatus == 0:
		return DRAFT
	if docstatus == 2:
		return CANCELLED
	lines = list(lines)
	if lines and all(is_done(line) for line in lines):
		return COMPLETED
	came_in = [line for line in lines if is_received(line)]
	if not came_in:
		return AUTHORIZED
	if all(is_received(line) or not needs_receipt(line) for line in lines):
		return RECEIVED
	return PARTLY_RECEIVED


def can_change_type(old_outcome: str, new_outcome: str, claim_closed: bool, has_result: bool) -> bool:
	"""A Repair line can become a Replace or a Refund while its claim is not Closed (as in OCA's `rma_repair`).
	`has_result` is true when the line already made the document of its outcome."""
	if old_outcome == new_outcome:
		return True
	return old_outcome == REPAIR and new_outcome in (REFUND, REPLACE) and not claim_closed and not has_result
