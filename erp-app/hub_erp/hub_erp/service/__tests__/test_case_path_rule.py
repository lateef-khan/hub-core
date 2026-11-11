# License: MIT

from hub_erp.service import case_path_rule as module
from hub_erp.service.types.case_facts import CaseFacts, Visit


def states(facts):
	return {step.key: step.state for step in module.steps(facts)}


# The case of the design's lab proof: an Issue, its Warranty Claim with a covered belt and a submitted Sales Order, and no
# Delivery Note yet. The bar reads Case done, Claim done, Order done, Shipped next, Visit only if needed.
SHIPPING = CaseFacts(
	claim="WC-1",
	issue="ISS-1",
	items=1,
	order="SO-1",
	order_submitted=True,
)


def test_a_submitted_order_with_nothing_shipped_makes_shipping_the_next_step():
	assert [(step.key, step.state) for step in module.steps(SHIPPING)] == [
		("case", "done"),
		("claim", "done"),
		("order", "done"),
		("shipped", "next"),
		("visit", "optional"),
	]


def test_the_next_step_says_what_to_do_and_the_done_ones_name_their_record():
	by_key = {step.key: step for step in module.steps(SHIPPING)}
	assert by_key["shipped"].action == "ship"
	assert (by_key["order"].doctype, by_key["order"].name) == ("Sales Order", "SO-1")
	assert (by_key["case"].doctype, by_key["case"].name) == ("Issue", "ISS-1")
	assert by_key["visit"].name is None


def test_items_that_are_on_no_order_make_the_order_the_next_step():
	facts = CaseFacts(claim="WC-1", issue="ISS-1", items=2, to_order=2)
	steps = {step.key: step for step in module.steps(facts)}
	assert (steps["order"].state, steps["order"].action) == ("next", "make_order")
	assert steps["shipped"].state == "todo"


def test_a_draft_order_holding_every_item_is_to_be_submitted():
	facts = CaseFacts(claim="WC-1", items=1, order="SO-1", order_submitted=False)
	steps = {step.key: step for step in module.steps(facts)}
	assert (steps["order"].state, steps["order"].action, steps["order"].name) == (
		"next",
		"submit_order",
		"SO-1",
	)


def test_items_on_a_draft_quotation_only_wait_for_the_quotation_to_be_submitted():
	facts = CaseFacts(claim="WC-1", items=1, quotation="QTN-1")
	order = {step.key: step for step in module.steps(facts)}["order"]
	assert (order.state, order.action, order.name) == ("next", "submit_quotation", "QTN-1")


def test_items_on_a_submitted_quotation_only_are_ordered_from_that_quotation():
	facts = CaseFacts(claim="WC-1", items=1, quotation="QTN-1", quotation_submitted=True)
	order = {step.key: step for step in module.steps(facts)}["order"]
	assert (order.state, order.action, order.doctype, order.name) == (
		"next",
		"order_quotation",
		"Quotation",
		"QTN-1",
	)


def test_a_submitted_order_is_not_done_while_an_item_waits_on_a_quotation():
	facts = CaseFacts(
		claim="WC-1", items=2, quotation="QTN-1", quotation_submitted=True, order="SO-1", order_submitted=True
	)
	order = {step.key: step for step in module.steps(facts)}["order"]
	assert (order.state, order.action, order.name) == ("next", "order_quotation", "QTN-1")


def test_an_order_that_leaves_an_item_out_is_not_done():
	facts = CaseFacts(claim="WC-1", items=2, to_order=1, order="SO-1", order_submitted=True)
	assert states(facts)["order"] == "next"


def test_a_claim_with_no_item_has_no_order_and_no_shipping():
	assert list(states(CaseFacts(claim="WC-1", issue="ISS-1"))) == ["case", "claim", "visit"]


def test_a_claim_of_no_issue_has_no_case_step():
	assert list(states(CaseFacts(claim="WC-1"))) == ["claim", "visit"]


def test_a_booked_visit_that_is_not_finished_is_the_next_step_once_the_items_are_shipped():
	facts = CaseFacts(
		claim="WC-1",
		items=1,
		order="SO-1",
		order_submitted=True,
		shipment=("Delivery Note", "DN-1"),
		shipped=True,
		visits=(Visit("TASK-1", done=False),),
	)
	assert states(facts) == {"claim": "done", "order": "done", "shipped": "done", "visit": "next"}
	visit = module.steps(facts)[-1]
	assert (visit.doctype, visit.name, visit.action) == ("Task", "TASK-1", "finish_visit")


def test_with_no_visit_the_visit_step_offers_to_book_one():
	assert module.steps(CaseFacts(claim="WC-1"))[-1].action == "book_visit"


def test_a_booked_visit_waits_behind_the_shipping():
	facts = CaseFacts(
		claim="WC-1", items=1, order="SO-1", order_submitted=True, visits=(Visit("TASK-1", done=False),)
	)
	assert states(facts) == {"claim": "done", "order": "done", "shipped": "next", "visit": "todo"}


def test_the_visit_step_names_the_newest_visit_and_is_done_when_every_visit_is():
	facts = CaseFacts(claim="WC-1", visits=(Visit("TASK-1", done=True), Visit("TASK-2", done=True)))
	visit = module.steps(facts)[-1]
	assert (visit.state, visit.name) == ("done", "TASK-2")
	open_second = CaseFacts(claim="WC-1", visits=(Visit("TASK-1", done=True), Visit("TASK-2", done=False)))
	assert module.steps(open_second)[-1].state == "next"


def test_a_closed_claim_has_no_next_step():
	facts = CaseFacts(claim="WC-1", closed=True, items=1, to_order=1)
	assert "next" not in states(facts).values()


def test_a_step_the_caller_may_not_read_is_hidden_and_is_never_the_next_step():
	facts = CaseFacts(claim="WC-1", items=1, to_order=1, hidden=frozenset({"order"}))
	steps = {step.key: step for step in module.steps(facts)}
	assert steps["order"].state == "hidden"
	assert steps["order"].name is None
	assert steps["shipped"].state == "next"


def test_a_claim_that_is_the_only_one_of_its_issue_is_no_numbered_try():
	assert module.claim_try(CaseFacts(claim="WC-1", issue="ISS-1", tries=("WC-1",))) is None
	assert module.claim_try(CaseFacts(claim="WC-1")) is None


def test_with_two_claims_the_newer_is_try_2_of_2_and_the_older_try_1_of_2():
	tries = ("WC-1", "WC-2")
	assert module.claim_try(CaseFacts(claim="WC-2", issue="ISS-1", tries=tries)) == (2, 2)
	assert module.claim_try(CaseFacts(claim="WC-1", issue="ISS-1", tries=tries)) == (1, 2)


def test_a_claim_that_is_not_among_the_tries_is_no_numbered_try():
	# A Cancelled claim, opened on its own form, is not counted, so it has no place in the count.
	assert module.claim_try(CaseFacts(claim="WC-3", issue="ISS-1", tries=("WC-1", "WC-2"))) is None
