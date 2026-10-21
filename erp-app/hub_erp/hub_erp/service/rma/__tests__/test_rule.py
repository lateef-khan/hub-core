# License: MIT

from types import SimpleNamespace

from hub_erp.service.rma import rule


def line(outcome, receive_unit=1, received_on=None, credit_note=None, returned_on=None, claim_closed=False):
	return SimpleNamespace(
		outcome=outcome,
		receive_unit=receive_unit,
		received_on=received_on,
		credit_note=credit_note,
		returned_on=returned_on,
		warranty_claim_closed=claim_closed,
	)


def test_a_unit_sent_in_for_repair_or_sent_back_always_comes_in_but_a_refund_or_replacement_only_when_its_type_says_so():
	assert rule.needs_receipt(line(rule.REPAIR, receive_unit=0))
	assert rule.needs_receipt(line(rule.RETURN, receive_unit=0))
	assert rule.needs_receipt(line(rule.REFUND, receive_unit=1))
	assert not rule.needs_receipt(line(rule.REPLACE, receive_unit=0))


def test_each_outcome_is_done_by_its_own_last_step():
	assert not rule.is_done(line(rule.REFUND))
	assert rule.is_done(line(rule.REFUND, credit_note="ACC-SINV-1"))
	assert not rule.is_done(line(rule.REPLACE))
	assert rule.is_done(line(rule.REPLACE, returned_on="2026-10-21"))
	assert rule.is_done(line(rule.RETURN, returned_on="2026-10-21"))
	assert not rule.is_done(line(rule.RETURN, received_on="2026-10-20"))


def test_a_repair_is_done_only_when_the_unit_went_back_and_the_claim_is_closed():
	assert not rule.is_done(line(rule.REPAIR, returned_on="2026-10-21"))
	assert not rule.is_done(line(rule.REPAIR, claim_closed=True))
	assert rule.is_done(line(rule.REPAIR, returned_on="2026-10-21", claim_closed=True))


def test_an_rma_is_a_draft_until_it_is_submitted_and_cancelled_after_a_cancel():
	assert rule.status_of(0, [line(rule.REPAIR)]) == rule.DRAFT
	assert rule.status_of(2, [line(rule.REPAIR)]) == rule.CANCELLED


def test_an_authorized_rma_goes_from_authorized_through_partly_received_to_received_and_completed():
	repair, back = line(rule.REPAIR), line(rule.RETURN)
	assert rule.status_of(1, [repair, back]) == rule.AUTHORIZED
	repair.received_on = "2026-10-20"
	assert rule.status_of(1, [repair, back]) == rule.PARTLY_RECEIVED
	back.received_on = "2026-10-20"
	assert rule.status_of(1, [repair, back]) == rule.RECEIVED
	back.returned_on = "2026-10-22"
	assert rule.status_of(1, [repair, back]) == rule.RECEIVED
	repair.returned_on, repair.warranty_claim_closed = "2026-10-23", True
	assert rule.status_of(1, [repair, back]) == rule.COMPLETED


def test_a_line_with_nothing_to_receive_does_not_hold_the_rma_at_partly_received():
	credit_only = line(rule.REFUND, receive_unit=0)
	repair = line(rule.REPAIR, received_on="2026-10-20")
	assert rule.status_of(1, [credit_only, repair]) == rule.RECEIVED
	assert rule.status_of(1, [credit_only]) == rule.AUTHORIZED
	credit_only.credit_note = "ACC-SINV-1"
	assert rule.status_of(1, [credit_only]) == rule.COMPLETED


def test_a_repair_line_can_become_a_replace_or_a_refund_only_while_its_claim_is_open_and_the_unit_is_here():
	assert rule.can_change_type(rule.REPAIR, rule.REPLACE, claim_closed=False, has_result=False)
	assert rule.can_change_type(rule.REPAIR, rule.REFUND, claim_closed=False, has_result=False)
	assert not rule.can_change_type(rule.REPAIR, rule.REPLACE, claim_closed=True, has_result=False)
	assert not rule.can_change_type(rule.REPAIR, rule.REPLACE, claim_closed=False, has_result=True)
	assert not rule.can_change_type(rule.REPLACE, rule.REFUND, claim_closed=False, has_result=False)
	assert not rule.can_change_type(rule.REPAIR, rule.RETURN, claim_closed=False, has_result=False)
	assert rule.can_change_type(rule.REPAIR, rule.REPAIR, claim_closed=True, has_result=True)
