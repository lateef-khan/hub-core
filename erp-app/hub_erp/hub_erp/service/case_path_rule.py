# License: MIT
"""The rule of the Case path bar: the steps of a case, and which one is next.

Plain functions with no framework in them, so `case_path.py`, which reads the records, and the tests use the same rule.

The chain is Case, Claim, Order, Shipped, Visit.

- Case and Claim are done: the bar is drawn from a claim. A claim that serves no Issue has no Case step.
- Order and Shipped are there when the claim has items or an order. Order is done when a submitted Sales Order holds every item,
  Shipped when every item has gone out. An item that waits on a Quotation only is ordered from that Quotation, so the Order step
  then names it.
- Visit is optional until one is booked. A visit that is booked and not finished is work still to do: finish it.

The first step that is not done, and is not optional, is `next`; the ones after it are `todo`. A closed claim has no next step.

An Issue may have several claims that are not Cancelled, one for each try. The bar follows one of them, and `claim_try` says which try
that is, so the Claim step can read "Claim 2 of 2".
"""

from typing import NamedTuple

from hub_erp.service.types.case_facts import CaseFacts
from hub_erp.service.types.path_step import PathStep

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SALES_ORDER = "Sales Order"
QUOTATION = "Quotation"
TASK = "Task"

CASE = "case"
CLAIM = "claim"
ORDER = "order"
SHIPPED = "shipped"
VISIT = "visit"

MAKE_ORDER = "make_order"
SUBMIT_ORDER = "submit_order"
ORDER_QUOTATION = "order_quotation"
SUBMIT_QUOTATION = "submit_quotation"
SHIP = "ship"
BOOK_VISIT = "book_visit"
FINISH_VISIT = "finish_visit"


class _Row(NamedTuple):
	key: str
	doctype: str | None
	name: str | None
	complete: bool
	optional: bool = False
	action: str | None = None


def steps(facts: CaseFacts) -> list[PathStep]:
	"""The steps of the claim's chain, with the states set."""
	rows = []
	if facts.issue:
		rows.append(_Row(CASE, ISSUE, facts.issue, True))
	rows.append(_Row(CLAIM, WARRANTY_CLAIM, facts.claim, True))
	if facts.items or facts.order:
		rows.append(_order_row(facts))
		doctype, name = facts.shipment or (None, None)
		rows.append(_Row(SHIPPED, doctype, name, facts.shipped, action=SHIP))
	visit = facts.visits[-1] if facts.visits else None
	rows.append(
		_Row(
			VISIT,
			TASK if visit else None,
			visit.name if visit else None,
			complete=bool(visit) and all(v.done for v in facts.visits),
			optional=not visit,
			action=FINISH_VISIT if visit else BOOK_VISIT,
		)
	)
	return _with_states(rows, facts.closed, facts.hidden)


def claim_try(facts: CaseFacts) -> tuple[int, int] | None:
	"""(position, count) of the claim among the tries of its Issue, oldest first. None when it is the only try, or is not one of them."""
	if len(facts.tries) < 2 or facts.claim not in facts.tries:
		return None
	return facts.tries.index(facts.claim) + 1, len(facts.tries)


def _order_row(facts: CaseFacts) -> _Row:
	"""Items on no document get a Sales Order made, a draft order is submitted, and items on a Quotation only are ordered
	from that Quotation once it is submitted."""
	ordered = bool(facts.order) and facts.order_submitted and not facts.to_order and not facts.quotation
	if facts.to_order or not (facts.order or facts.quotation):
		return _Row(ORDER, SALES_ORDER, facts.order, ordered, action=MAKE_ORDER)
	if (facts.order and not facts.order_submitted) or not facts.quotation:
		return _Row(ORDER, SALES_ORDER, facts.order, ordered, action=SUBMIT_ORDER)
	action = ORDER_QUOTATION if facts.quotation_submitted else SUBMIT_QUOTATION
	return _Row(ORDER, QUOTATION, facts.quotation, ordered, action=action)


def _with_states(rows: list[_Row], closed: bool, hidden: frozenset[str]) -> list[PathStep]:
	result = []
	next_found = closed
	for row in rows:
		if row.key in hidden:
			result.append(PathStep(row.key, "hidden"))
		elif row.complete:
			result.append(PathStep(row.key, "done", row.doctype, row.name))
		elif row.optional:
			result.append(PathStep(row.key, "optional", row.doctype, row.name, row.action))
		elif not next_found:
			next_found = True
			result.append(PathStep(row.key, "next", row.doctype, row.name, row.action))
		else:
			result.append(PathStep(row.key, "todo", row.doctype, row.name))
	return result
