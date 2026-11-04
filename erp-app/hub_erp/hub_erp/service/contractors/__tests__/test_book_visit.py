# License: MIT
"""Book visit: a contractor gets an offer, not a booking; "No contractor can take it" writes the reason."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import api as module


class Refused(Exception):
	pass


class Denied(Exception):
	pass


@pytest.fixture
def site():
	"""TASK-1, an open visit with no contractor, a person who may edit it, and Bay Gym Techs, a contractor."""
	visit = SimpleNamespace(
		name="TASK-1",
		contractor=None,
		no_contractor_reason="Nobody serves the area",
		assignment_status="Needs a Person",
		assignment_note="The rule found no one",
		check_permission=mock.Mock(),
		save=mock.Mock(),
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "offers") as offers,
		mock.patch.object(module, "check_contractor") as check_contractor,
		mock.patch.object(module, "format_datetime", side_effect=lambda value: f"on {value}"),
		mock.patch.object(module, "flt", lambda value: float(value or 0)),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = lambda message, exc=Refused: (_ for _ in ()).throw(exc(message))
		frappe.session.user = "rep@example.com"
		frappe.get_doc.return_value = visit
		offers.OFFERED = "Offered"
		offers.BOOKED = "Booked by a Person"
		offers.offer_to.return_value = SimpleNamespace(reply_by="2026-11-05 09:00")
		yield SimpleNamespace(frappe=frappe, offers=offers, visit=visit, check_contractor=check_contractor)


def test_a_pick_offers_the_visit_to_the_contractor_and_books_nothing(site):
	booked = module.book_visit("TASK-1", contractor="Bay Gym Techs")

	site.visit.check_permission.assert_called_once_with("write")
	site.check_contractor.assert_called_once_with("Bay Gym Techs")
	site.offers.offer_to.assert_called_once_with(site.visit, "Bay Gym Techs", None)
	assert (site.visit.contractor, site.visit.no_contractor_reason) == (None, None)
	assert (site.visit.assignment_status, site.visit.assignment_note) == ("Offered", None)
	site.visit.save.assert_called_once_with()
	assert booked == {"task": "TASK-1", "contractor": "Bay Gym Techs", "reply_by": "on 2026-11-05 09:00"}


def test_the_hours_the_office_picked_are_the_hours_the_offer_estimates(site):
	module.book_visit("TASK-1", contractor="Bay Gym Techs", estimate_hours="2.5")

	site.offers.offer_to.assert_called_once_with(site.visit, "Bay Gym Techs", 2.5)


@pytest.mark.parametrize("hours", [0, "-1"])
def test_hours_that_are_not_more_than_nothing_are_refused(site, hours):
	with pytest.raises(Refused, match="must be more than 0"):
		module.book_visit("TASK-1", contractor="Bay Gym Techs", estimate_hours=hours)

	site.offers.offer_to.assert_not_called()
	site.visit.save.assert_not_called()


def test_a_visit_that_has_a_contractor_is_not_offered_to_another(site):
	site.visit.contractor = "Valley Repair"

	with pytest.raises(Refused, match="Valley Repair has this visit"):
		module.book_visit("TASK-1", contractor="Bay Gym Techs")

	site.offers.offer_to.assert_not_called()
	site.visit.save.assert_not_called()


def test_a_supplier_that_is_no_contractor_is_not_offered_the_visit(site):
	site.check_contractor.side_effect = Refused

	with pytest.raises(Refused):
		module.book_visit("TASK-1", contractor="Parts Inc")

	site.offers.offer_to.assert_not_called()
	site.visit.save.assert_not_called()


def test_a_person_who_may_not_edit_the_visit_cannot_offer_it(site):
	site.visit.check_permission.side_effect = Denied

	with pytest.raises(Denied):
		module.book_visit("TASK-1", contractor="Bay Gym Techs")

	site.offers.offer_to.assert_not_called()


def test_no_contractor_writes_the_reason_withdraws_open_offers_and_makes_no_offer(site):
	site.visit.contractor = "Valley Repair"

	booked = module.book_visit("TASK-1", no_contractor_reason="  Nobody serves the area this week  ")

	assert site.visit.contractor is None
	assert site.visit.no_contractor_reason == "Nobody serves the area this week"
	assert (site.visit.assignment_status, site.visit.assignment_note) == ("Booked by a Person", None)
	site.offers.withdraw_open.assert_called_once_with("TASK-1", "rep@example.com booked the visit.")
	site.offers.offer_to.assert_not_called()
	assert booked == {"task": "TASK-1", "contractor": "", "reply_by": ""}


@pytest.mark.parametrize(
	("contractor", "reason"), [(None, None), ("Bay Gym Techs", "Nobody serves the area"), (None, "   ")]
)
def test_a_contractor_or_a_reason_is_needed_and_not_both(site, contractor, reason):
	with pytest.raises(Refused, match="Pick a contractor, or say why"):
		module.book_visit("TASK-1", contractor=contractor, no_contractor_reason=reason)

	site.visit.save.assert_not_called()
