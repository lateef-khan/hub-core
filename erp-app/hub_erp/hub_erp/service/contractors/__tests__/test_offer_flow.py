# License: MIT

from datetime import datetime

import pytest

from hub_erp.service.contractors import offer_flow as module
from hub_erp.service.contractors.assignment_rule import Rule
from hub_erp.service.offer_rules.names import A_PERSON, NEXT_IN_TURN

NOW = datetime(2026, 10, 28, 9, 0)


def rows(*names, preferred=None):
	return [{"supplier": name, "preferred": preferred, "skill_names": []} for name in names]


RANKED = rows("First", "Second", "Third", "Fourth")
RULE = Rule("Auto", auto_assign=True, max_offers=3, reply_days=3, after_limit=NEXT_IN_TURN)


def offer(contractor, status, reply_by=None):
	return module.Offer(contractor, status, reply_by)


def test_a_new_job_is_offered_to_the_first_contractor_of_the_ranked_list():
	assert module.next_step(RULE, RANKED, []) == module.Step(module.OFFER, contractor="First")


def test_the_job_waits_while_an_offer_is_open_and_is_done_once_one_is_accepted():
	assert module.next_step(RULE, RANKED, [offer("First", module.OFFERED)]).action == module.WAIT
	accepted = [offer("First", module.DECLINED), offer("Second", module.ACCEPTED)]
	assert module.next_step(RULE, RANKED, accepted).action == module.DONE


@pytest.mark.parametrize("status", [module.DECLINED, module.EXPIRED])
def test_a_declined_or_expired_offer_sends_the_job_to_the_next_contractor(status):
	step = module.next_step(RULE, RANKED, [offer("First", status)])
	assert step == module.Step(module.OFFER, contractor="Second")


# The rule: "the job goes to the next contractor by itself, up to the max offers, then onto the list for a person."
def test_after_the_most_offers_the_job_needs_a_person():
	offers = [
		offer("First", module.DECLINED),
		offer("Second", module.EXPIRED),
		offer("Third", module.DECLINED),
	]
	assert module.next_step(RULE, RANKED, offers) == module.Step(
		module.NEEDS_PERSON, reason=module.MOST_OFFERS
	)


# A withdrawn offer is not the contractor saying no, so it does not count toward the most offers, and its contractor may be offered again.
def test_a_withdrawn_offer_does_not_count_toward_the_most_offers():
	offers = [
		offer("First", module.WITHDRAWN),
		offer("Second", module.DECLINED),
		offer("Third", module.DECLINED),
	]
	assert module.next_step(RULE, RANKED, offers) == module.Step(module.OFFER, contractor="First")


def test_the_contractor_of_a_withdrawn_offer_is_offered_the_job_again():
	assert module.next_step(RULE, RANKED, [offer("First", module.WITHDRAWN)]) == module.Step(
		module.OFFER, contractor="First"
	)


def test_with_no_contractor_left_to_offer_the_job_needs_a_person():
	assert module.next_step(RULE, rows("First"), [offer("First", module.DECLINED)]) == module.Step(
		module.NEEDS_PERSON, reason=module.NO_ONE_LEFT
	)
	assert module.next_step(RULE, [], []).reason == module.NO_ONE_LEFT


def test_a_rule_that_sends_an_unanswered_job_to_a_person_does_so_after_one_expiry():
	rule = Rule("Person", auto_assign=True, max_offers=3, after_limit=A_PERSON)
	assert module.next_step(rule, RANKED, [offer("First", module.EXPIRED)]) == module.Step(
		module.NEEDS_PERSON, reason=module.NO_REPLY
	)
	assert module.next_step(rule, RANKED, [offer("First", module.DECLINED)]).contractor == "Second"


def test_the_next_contractor_is_one_the_rule_may_offer_to():
	rule = Rule("Preferred only", auto_assign=True, offer_preferred=True, offer_others=False)
	ranked = rows("Dealer pick", preferred=1) + rows("Nearby")
	assert module.next_step(rule, ranked, []).contractor == "Dealer pick"
	assert (
		module.next_step(rule, ranked, [offer("Dealer pick", module.DECLINED)]).reason == module.NO_ONE_LEFT
	)


def test_the_reply_time_counts_from_the_offer_and_only_open_offers_are_overdue():
	sent = datetime(2026, 10, 25, 9, 0)
	assert module.reply_by(sent, RULE) == NOW
	due = offer("First", module.OFFERED, NOW)
	later = offer("Second", module.OFFERED, datetime(2026, 10, 28, 9, 1))
	answered = offer("Third", module.DECLINED, datetime(2026, 10, 1))
	assert module.overdue([due, later, answered], NOW) == [due]


EXPIRES = 2_000_000


@pytest.mark.parametrize(
	("signature_ok", "status", "now", "expected"),
	[
		(True, module.OFFERED, EXPIRES - 1, module.LINK_OK),
		(False, module.OFFERED, EXPIRES - 1, module.LINK_INVALID),
		(True, None, EXPIRES - 1, module.LINK_INVALID),
		(True, module.ACCEPTED, EXPIRES - 1, module.LINK_USED),
		(True, module.DECLINED, EXPIRES - 1, module.LINK_USED),
		(True, module.WITHDRAWN, EXPIRES - 1, module.LINK_CLOSED),
		(True, module.EXPIRED, EXPIRES - 1, module.LINK_EXPIRED),
		(True, module.OFFERED, EXPIRES, module.LINK_EXPIRED),
	],
)
def test_a_link_works_once_while_its_offer_is_open_and_before_its_reply_time(
	signature_ok, status, now, expected
):
	assert module.link_state(signature_ok, status, EXPIRES, now) == expected


@pytest.mark.parametrize(
	("reason", "note", "kept"),
	[
		("Too far", "An hour away", "Too far: An hour away"),
		("Price", None, "Price"),
		(None, "Not this week", "Not this week"),
		("  Other ", "  ", "Other"),
		(None, None, None),
		("", "", None),
	],
)
def test_a_decline_keeps_the_reason_then_the_note(reason, note, kept):
	assert module.decline_note(reason, note) == kept
