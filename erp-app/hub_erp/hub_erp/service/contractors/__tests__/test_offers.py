# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors import offers as module

NOW = 1_000_000


class Refused(Exception):
	pass


class Denied(Exception):
	pass


@pytest.fixture
def site():
	"""OFFER-1 of visit TASK-1 to Bay Gym Techs, Offered until NOW + 10, and a staff user who may edit the visit."""
	offer = {
		"status": offer_flow.OFFERED,
		"link_expires": NOW + 10,
		"reference_doctype": "Task",
		"reference_name": "TASK-1",
		"contractor": "Bay Gym Techs",
		"name": "OFFER-1",
	}

	def get_value(doctype, name, fields, as_dict=False, for_update=False):
		if doctype != module.OFFER or name != "OFFER-1":
			return None
		if as_dict:
			return SimpleNamespace(**{field: offer[field] for field in fields})
		return offer[fields]

	def db_set(values):
		offer.update(values)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "advance") as advance,
		mock.patch.object(module, "comment") as comment,
		mock.patch.object(module, "now_datetime", return_value="2026-10-28 09:00:00"),
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		clock.time.return_value = NOW
		frappe.throw.side_effect = lambda message, exc=Refused: (_ for _ in ()).throw(exc(message))
		frappe.DoesNotExistError = Refused
		frappe.db.get_value.side_effect = get_value
		frappe.get_doc.return_value = SimpleNamespace(**offer, db_set=db_set)
		yield SimpleNamespace(
			frappe=frappe, offer=offer, clock=clock, advance=advance, comment=comment, db_set=db_set
		)


def test_staff_accepting_an_open_offer_gives_the_visit_to_the_contractor(site):
	assert module.answer_by_staff("OFFER-1", "1") == offer_flow.ACCEPTED
	site.frappe.has_permission.assert_called_once_with("Task", "write", "TASK-1", throw=True)
	site.frappe.db.set_value.assert_called_once_with(
		"Task",
		"TASK-1",
		{
			"contractor": "Bay Gym Techs",
			"no_contractor_reason": None,
			"assignment_status": "Accepted",
			"assignment_note": None,
		},
	)
	site.advance.assert_not_called()


def test_staff_declining_an_open_offer_sends_the_visit_to_the_next_contractor(site):
	assert module.answer_by_staff("OFFER-1", 0) == offer_flow.DECLINED
	site.frappe.db.set_value.assert_not_called()
	site.advance.assert_called_once_with("TASK-1")


@pytest.mark.parametrize(
	("status", "now", "message"),
	[
		(offer_flow.ACCEPTED, NOW, "This offer was already answered."),
		(offer_flow.DECLINED, NOW, "This offer was already answered."),
		(offer_flow.WITHDRAWN, NOW, "This offer is closed: the visit was booked another way."),
		(offer_flow.EXPIRED, NOW, "The time to answer this offer has passed."),
		(offer_flow.OFFERED, NOW + 10, "The time to answer this offer has passed."),
	],
)
def test_staff_cannot_answer_an_offer_a_link_could_not_answer(site, status, now, message):
	site.offer["status"] = status
	site.clock.time.return_value = now
	with pytest.raises(Refused, match=message):
		module.answer_by_staff("OFFER-1", 1)
	assert site.offer["status"] == status
	site.frappe.db.set_value.assert_not_called()
	site.advance.assert_not_called()


def test_staff_who_may_not_edit_the_visit_cannot_answer(site):
	site.frappe.has_permission.side_effect = Denied
	with pytest.raises(Denied):
		module.answer_by_staff("OFFER-1", 1)
	assert site.offer["status"] == offer_flow.OFFERED


def test_an_offer_that_is_not_there_is_refused(site):
	with pytest.raises(Refused):
		module.answer_by_staff("OFFER-9", 1)


def test_an_answer_to_an_offer_no_longer_open_changes_nothing(site):
	site.offer["status"] = offer_flow.ACCEPTED
	assert module.answer("OFFER-1", False) is False
	site.advance.assert_not_called()
	site.comment.assert_not_called()
