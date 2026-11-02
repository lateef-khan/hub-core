# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors import offers as module

NOW = 1_000_000


class Row(dict):
	"""A row read `as_dict`, like `frappe._dict`."""

	__getattr__ = dict.get


class Refused(Exception):
	pass


class Denied(Exception):
	pass


@pytest.fixture
def site():
	"""OFFER-1 of visit TASK-1 to Bay Gym Techs, Offered until NOW + 10, and a staff user who may edit the visit. TASK-1
	is Open with no contractor."""
	visit = {"name": "TASK-1", "contractor": None, "status": "Open"}
	offer = {
		"status": offer_flow.OFFERED,
		"link_expires": NOW + 10,
		"reference_doctype": "Task",
		"reference_name": "TASK-1",
		"contractor": "Bay Gym Techs",
		"name": "OFFER-1",
	}

	def get_value(doctype, name, fields, as_dict=False, for_update=False):
		if doctype == module.TASK and name == "TASK-1":
			return Row({field: visit[field] for field in fields})
		if doctype != module.OFFER or name != "OFFER-1":
			return None
		if as_dict:
			return SimpleNamespace(**{field: offer[field] for field in fields})
		return offer[fields]

	def db_set(values):
		offer.update(values)

	def withdraw_open(task, note):
		if task == "TASK-1" and offer["status"] == offer_flow.OFFERED:
			offer.update(status=offer_flow.WITHDRAWN, note=note)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "advance") as advance,
		mock.patch.object(module, "comment") as comment,
		mock.patch.object(module, "withdraw_open", side_effect=withdraw_open) as withdraw,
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
			frappe=frappe,
			offer=offer,
			visit=visit,
			clock=clock,
			advance=advance,
			comment=comment,
			withdraw=withdraw,
			db_set=db_set,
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
		(offer_flow.WITHDRAWN, NOW, "This offer is closed: the visit was booked or closed another way."),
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


@pytest.mark.parametrize(
	("contractor", "status", "note"),
	[
		("Coast Fitness Repair", "Open", "The visit was given to Coast Fitness Repair."),
		(None, "Cancelled", "The visit is Cancelled."),
		(None, "Completed", "The visit is Completed."),
	],
)
def test_an_answer_to_an_offer_whose_visit_was_closed_another_way_withdraws_it(
	site, contractor, status, note
):
	site.visit.update(contractor=contractor, status=status)
	assert module.answer("OFFER-1", True) is False
	assert site.offer["status"] == offer_flow.WITHDRAWN
	assert site.offer["note"] == note
	site.frappe.db.set_value.assert_not_called()
	site.advance.assert_not_called()
	site.comment.assert_not_called()


def test_staff_accepting_an_offer_whose_visit_has_a_contractor_is_told_it_is_closed(site):
	site.visit["contractor"] = "Coast Fitness Repair"
	with pytest.raises(Refused, match="This offer is closed"):
		module.answer_by_staff("OFFER-1", 1)
	site.frappe.db.set_value.assert_not_called()


def visit_doc(before=None, **fields):
	"""A saved visit. `before`: its values before the save (no contractor, unless it says one)."""
	before = before or {}
	values = {
		"name": "TASK-1",
		"contractor": None,
		"status": "Open",
		"assignment_status": None,
		"warranty_claim": "WC-1",
		**fields,
	}
	return SimpleNamespace(
		name=values["name"],
		get=values.get,
		db_set=values.update,
		has_value_changed=lambda field: values.get(field) != before.get(field),
	)


@pytest.mark.parametrize(
	("fields", "note"),
	[
		({"contractor": "Coast Fitness Repair"}, "The visit was given to Coast Fitness Repair."),
		({"status": "Cancelled"}, "The visit is Cancelled."),
		({"status": "Completed"}, "The visit is Completed."),
	],
)
def test_saving_a_visit_closed_another_way_withdraws_its_open_offers(fields, note):
	with (
		mock.patch.object(module, "withdraw_open") as withdraw,
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(visit_doc(**fields))
	withdraw.assert_called_once_with("TASK-1", note)
	frappe.enqueue.assert_not_called()


def test_saving_an_open_visit_with_no_contractor_leaves_its_offers_alone():
	with (
		mock.patch.object(module, "withdraw_open") as withdraw,
		mock.patch.object(module, "rules") as rules,
		mock.patch.object(module, "frappe"),
	):
		rules.rule_for.return_value = None
		module.on_task_update(visit_doc(assignment_status="Offered"))
	withdraw.assert_not_called()


@pytest.mark.parametrize(
	("assignment", "fields", "status", "note"),
	[
		("Needs a Person", {"status": "Cancelled"}, None, "The visit is Cancelled."),
		("Offered", {"status": "Completed"}, None, "The visit is Completed."),
		(
			"Offered",
			{"contractor": "Coast Fitness Repair"},
			"Booked by a Person",
			"The visit was given to Coast Fitness Repair.",
		),
		(
			"Needs a Person",
			{"contractor": "Coast Fitness Repair"},
			"Booked by a Person",
			"The visit was given to Coast Fitness Repair.",
		),
	],
)
def test_a_visit_closed_another_way_leaves_the_offers_and_the_needs_a_person_list(
	assignment, fields, status, note
):
	visit = visit_doc(assignment_status=assignment, **fields)
	with (
		mock.patch.object(module, "withdraw_open"),
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(visit)
	assert (visit.get("assignment_status"), visit.get("assignment_note")) == (status, note)


@pytest.mark.parametrize("assignment", ["Accepted", "Booked by a Person"])
def test_a_visit_a_contractor_took_keeps_how_it_was_taken(assignment):
	visit = visit_doc(
		before={"contractor": "Coast Fitness Repair"},
		assignment_status=assignment,
		contractor="Coast Fitness Repair",
		status="Completed",
	)
	with (
		mock.patch.object(module, "withdraw_open"),
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(visit)
	assert visit.get("assignment_status") == assignment


def test_a_booking_records_one_accepted_offer_to_each_contractor_booked():
	"""Book visit A, then B, then A again: A and B each have one Accepted offer, named for the person who booked."""
	saved = []

	def exists(doctype, filters):
		return any(all(row.get(field) == value for field, value in filters.items()) for row in saved)

	def get_doc(values):
		return SimpleNamespace(insert=lambda ignore_permissions: saved.append(values))

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "now_datetime", return_value="2026-11-02 10:00:00"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.session.user = "rep@example.com"
		frappe.db.exists.side_effect = exists
		frappe.get_doc.side_effect = get_doc
		for contractor in ("Bay Gym Techs", "Valley Repair", "Bay Gym Techs"):
			module.record_booking("TASK-1", contractor)

	assert [(row["contractor"], row["status"]) for row in saved] == [
		("Bay Gym Techs", "Accepted"),
		("Valley Repair", "Accepted"),
	]
	assert {row["reference_name"] for row in saved} == {"TASK-1"}
	assert saved[0]["note"] == "rep@example.com booked the visit."


def test_a_visit_saved_with_a_new_contractor_records_the_booking_and_one_saved_again_does_not():
	with (
		mock.patch.object(module, "record_booking") as record,
		mock.patch.object(module, "withdraw_open"),
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(
			visit_doc(before={"contractor": "Bay Gym Techs"}, contractor="Coast Fitness Repair")
		)
		module.on_task_update(
			visit_doc(before={"contractor": "Coast Fitness Repair"}, contractor="Coast Fitness Repair")
		)
		module.on_task_update(visit_doc(before={"contractor": "Coast Fitness Repair"}))

	record.assert_called_once_with("TASK-1", "Coast Fitness Repair")


def test_a_recorded_booking_does_not_stop_the_rule_from_offering_the_visit_once_its_contractor_is_cleared():
	"""The office gave the visit to Bay Gym Techs on its form, then cleared the Contractor: the rule offers it again."""
	offers = [
		Row(
			reference_doctype="Task",
			reference_name="TASK-1",
			contractor="Bay Gym Techs",
			status=offer_flow.ACCEPTED,
			reply_by=None,
			rule=None,
		)
	]

	def kept(value, wanted):
		return bool(value) if wanted == ("is", "set") else value == wanted

	def get_all(doctype, filters, fields, order_by):
		assert doctype == module.OFFER
		return [row for row in offers if all(kept(row.get(f), wanted) for f, wanted in filters.items())]

	rule = SimpleNamespace(name="Austin rule", auto_assign=1, steps=[], max_offers=3, reply_days=2)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "rules") as rules,
		mock.patch.object(
			module.explorer, "contractor_rows", return_value=[{"supplier": "Valley Repair", "left_out": ""}]
		),
		mock.patch.object(offer_flow, "may_offer", return_value=True),
		mock.patch.object(module, "make_offer") as make_offer,
	):
		frappe.get_doc.return_value = visit_doc()
		frappe.get_all.side_effect = get_all
		rules.rule_for.return_value = rule

		assert module.advance("TASK-1") == offer_flow.OFFER

	make_offer.assert_called_once_with(frappe.get_doc.return_value, rule, "Valley Repair", 1)
