# License: MIT

from datetime import datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import offer_flow
from hub_erp.service.contractors import offers as module
from hub_erp.service.contractors.assignment_rule import Rule
from hub_erp.service.contractors.ranking import RankingSteps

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
	visit = {
		"name": "TASK-1",
		"contractor": None,
		"status": "Open",
		"company": "Sole Co",
		"project": "PROJ-1",
		"exp_start_date": None,
		"exp_end_date": None,
	}
	offer = {
		"status": offer_flow.OFFERED,
		"link_expires": NOW + 10,
		"reference_doctype": "Task",
		"reference_name": "TASK-1",
		"party_type": "Supplier",
		"party": "Bay Gym Techs",
		"name": "OFFER-1",
		"estimate_hours": 1.5,
		"purchase_order": None,
		"rule": "RULE-1",
		"booked_by": None,
	}

	def get_value(doctype, name, fields, as_dict=False, for_update=False):
		if doctype == module.TASK and name == "TASK-1":
			return Row({field: visit[field] for field in fields})
		if doctype != module.OFFER or name != "OFFER-1":
			return None
		if as_dict:
			return SimpleNamespace(**{field: offer[field] for field in fields})
		return offer[fields]

	def withdraw_open(task, note):
		if task == "TASK-1" and offer["status"] == offer_flow.OFFERED:
			offer.update(status=offer_flow.WITHDRAWN, note=note)

	saved = []
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "advance") as advance,
		mock.patch.object(module, "comment") as comment,
		mock.patch.object(module, "dispatcher_rule"),
		mock.patch.object(module, "withdraw_open", side_effect=withdraw_open) as withdraw,
		mock.patch.object(module, "now_datetime", return_value="2026-10-28 09:00:00"),
		mock.patch.object(module, "cint", lambda value: int(value or 0)),
		mock.patch.object(module, "flt", lambda value: float(value or 0)),
		mock.patch.object(module.settings, "estimate_hours", return_value=1.0),
		mock.patch.object(
			module.purchase_order, "order_values", return_value={"doctype": "Purchase Order"}
		) as order_values,
		mock.patch.object(module.purchase_order, "place", return_value="PUR-ORD-1") as place,
		# A visit fee of $49 and $95 an hour on the contractor's Price List; RULE-1 offers nothing above $150.
		mock.patch.object(
			module.explorer,
			"priced_contractor",
			side_effect=lambda contractor, hours: (None, {"estimate": round(49 + 95 * hours, 2)}),
		),
		mock.patch.object(
			module.rules,
			"named_rule",
			return_value=Rule(name="RULE-1", steps=RankingSteps(use_price=True, max_estimate=150)),
		),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.purchase_order, "_", side_effect=lambda text: text),
	):
		clock.time.return_value = NOW
		frappe.throw.side_effect = lambda message, exc=Refused: (_ for _ in ()).throw(exc(message))
		frappe.DoesNotExistError = Refused
		frappe.db.get_value.side_effect = get_value
		doc = SimpleNamespace(**offer)

		def save(ignore_permissions=False):
			saved.append(ignore_permissions)
			offer.update(
				status=doc.status,
				replied_on=doc.replied_on,
				note=getattr(doc, "note", None),
				purchase_order=doc.purchase_order,
			)

		doc.save = save
		frappe.get_doc.return_value = doc
		yield SimpleNamespace(
			frappe=frappe,
			offer=offer,
			visit=visit,
			clock=clock,
			advance=advance,
			comment=comment,
			withdraw=withdraw,
			saved=saved,
			doc=doc,
			order_values=order_values,
			place=place,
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


def test_an_accept_orders_the_estimated_hours_and_keeps_the_order_on_the_offer(site):
	site.doc.estimate_hours = 2.5

	assert module.answer("OFFER-1", True) is True

	assert site.order_values.call_args.args[0] == "Bay Gym Techs"
	assert site.order_values.call_args.args[1].company == "Sole Co"
	assert site.order_values.call_args.args[2] == 2.5
	site.place.assert_called_once_with({"doctype": "Purchase Order"})
	assert (site.offer["status"], site.offer["purchase_order"]) == (offer_flow.ACCEPTED, "PUR-ORD-1")
	site.comment.assert_any_call(
		"TASK-1", "Purchase Order PUR-ORD-1 was made for Bay Gym Techs, who accepted the visit (OFFER-1)."
	)


def test_an_offer_made_before_estimated_hours_orders_the_hours_of_support_settings(site):
	site.doc.estimate_hours = None

	module.answer("OFFER-1", True)

	assert site.order_values.call_args.args[2] == 1.0


def test_an_order_that_cannot_be_made_leaves_the_offer_open_and_the_visit_as_it_was(site):
	site.place.side_effect = Refused("Item Visit fee is disabled")

	with pytest.raises(Refused, match="Item Visit fee is disabled"):
		module.answer("OFFER-1", True)

	assert site.offer["status"] == offer_flow.OFFERED
	assert site.saved == []
	site.frappe.db.set_value.assert_not_called()
	site.comment.assert_not_called()


def test_an_accept_with_no_price_to_order_is_refused_and_the_visit_goes_to_a_person(site):
	site.order_values.return_value = None

	with pytest.raises(module.purchase_order.CannotAcceptOnline, match="cannot be accepted online"):
		module.answer("OFFER-1", True)

	offer_values = site.frappe.db.set_value.call_args_list[0].args
	assert offer_values[:2] == ("Assignment Offer", "OFFER-1")
	assert offer_values[2]["status"] == offer_flow.WITHDRAWN
	assert "no price to order" in offer_values[2]["note"]
	site.place.assert_not_called()
	assert site.frappe.db.set_value.call_args_list[1].args == (
		"Task",
		"TASK-1",
		{"assignment_status": "Needs a Person", "assignment_note": offer_values[2]["note"]},
	)
	# The refusal is raised as an error, which rolls the request back: the move to a person is committed first.
	site.frappe.db.commit.assert_called_once_with()


def test_staff_who_press_accept_on_an_offer_with_no_price_are_told_to_call_the_contractor_another_way(site):
	site.order_values.return_value = None

	with pytest.raises(
		module.purchase_order.CannotAcceptOnline,
		match="This job cannot be accepted online. Please call the office.",
	):
		module.answer_by_staff("OFFER-1", 1)


def test_a_decline_orders_nothing(site):
	module.answer("OFFER-1", False)

	site.order_values.assert_not_called()
	site.place.assert_not_called()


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


def test_saving_a_visit_that_a_rule_offers_by_itself_asks_for_the_merged_job():
	with (
		mock.patch.object(module, "run_soon") as run_soon,
		mock.patch.object(module, "rules") as rules,
		mock.patch.object(module, "frappe"),
	):
		rules.rule_for.return_value = SimpleNamespace(auto_assign=1)
		module.start(visit_doc(warranty_claim="WC-1"))
	run_soon.assert_called_once_with(module.JOB, ["TASK-1"], "short")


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
	("before", "fields", "holder", "why"),
	[
		(
			{"status": "Open", "contractor": "Acme"},
			{"status": "Cancelled", "contractor": "Acme"},
			None,
			"The visit is Cancelled.",
		),
		({"contractor": "Acme"}, {"contractor": "Bolt"}, "Bolt", "The visit was given to Bolt."),
		({"contractor": "Acme"}, {"contractor": None}, None, "The visit has no contractor any more."),
	],
)
def test_a_visit_that_leaves_its_contractor_has_that_contractors_order_released(before, fields, holder, why):
	with (
		mock.patch.object(module.purchase_order, "release") as release,
		mock.patch.object(module, "record_booking"),
		mock.patch.object(module, "withdraw_open"),
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(visit_doc(before=before, **fields))

	release.assert_called_once_with("TASK-1", holder, why)


@pytest.mark.parametrize(
	("before", "fields"),
	[
		({"contractor": "Acme"}, {"contractor": "Acme"}),
		({"status": "Cancelled"}, {"status": "Cancelled"}),
		({"contractor": "Acme"}, {"contractor": "Acme", "status": "Completed"}),
	],
)
def test_a_visit_saved_again_or_finished_with_its_contractor_releases_no_order(before, fields):
	with (
		mock.patch.object(module.purchase_order, "release") as release,
		mock.patch.object(module, "record_booking"),
		mock.patch.object(module, "withdraw_open"),
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		module.on_task_update(visit_doc(before=before, **fields))

	release.assert_not_called()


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

	assert [(row["party"], row["status"]) for row in saved] == [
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
			party_type="Supplier",
			party="Bay Gym Techs",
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


def test_an_accept_saves_the_offer_so_a_notification_on_it_sees_the_answer(site):
	assert module.answer("OFFER-1", True) is True
	assert site.offer["status"] == offer_flow.ACCEPTED
	assert site.offer["replied_on"] == "2026-10-28 09:00:00"
	assert site.saved == [True]


def test_a_decline_keeps_the_reason_in_the_offer_and_on_the_visits_timeline(site):
	assert module.answer("OFFER-1", False, "Too far: Over an hour away") is True
	assert site.offer["status"] == offer_flow.DECLINED
	assert site.offer["note"] == "Too far: Over an hour away"
	site.comment.assert_called_once_with(
		"TASK-1", "Bay Gym Techs declined the visit (OFFER-1). Too far: Over an hour away"
	)
	site.advance.assert_called_once_with("TASK-1")


def test_a_decline_with_no_reason_leaves_the_note_alone(site):
	module.answer("OFFER-1", False)
	assert site.offer["note"] is None
	site.comment.assert_called_once_with("TASK-1", "Bay Gym Techs declined the visit (OFFER-1).")


def test_the_office_withdrawing_an_open_offer_takes_it_back_and_the_visit_needs_a_person(site):
	site.frappe.session.user = "rep@example.com"
	with mock.patch.object(module, "needs_person") as needs_person:
		assert module.withdraw_by_staff("OFFER-1") == offer_flow.WITHDRAWN
	site.frappe.has_permission.assert_called_once_with("Task", "write", "TASK-1", throw=True)
	site.frappe.db.set_value.assert_called_once_with(
		"Assignment Offer",
		"OFFER-1",
		{"status": "Withdrawn", "note": "rep@example.com withdrew the offer."},
	)
	# RULE-1 names no "Then a Person" rule.
	needs_person.assert_called_once_with(
		site.frappe.get_doc.return_value, "rep@example.com withdrew the offer.", ""
	)


@pytest.mark.parametrize("status", [offer_flow.ACCEPTED, offer_flow.DECLINED, offer_flow.EXPIRED])
def test_only_an_open_offer_can_be_withdrawn(site, status):
	site.offer["status"] = status
	with pytest.raises(Refused, match="Only an open offer can be withdrawn."):
		module.withdraw_by_staff("OFFER-1")
	site.frappe.db.set_value.assert_not_called()


def test_staff_who_may_not_edit_the_visit_cannot_withdraw_its_offer(site):
	site.frappe.has_permission.side_effect = Denied
	with pytest.raises(Denied):
		module.withdraw_by_staff("OFFER-1")
	site.frappe.db.set_value.assert_not_called()


def test_a_withdraw_of_an_offer_that_is_not_there_is_refused(site):
	with pytest.raises(Refused):
		module.withdraw_by_staff("OFFER-9")


# Book visit makes an offer


SENT = datetime(2026, 11, 3, 9, 0)


@pytest.fixture
def booking():
	"""Book visit's offer for TASK-1 on a site with `clock` at NOW. `made` collects what `make_offer` writes."""
	made = []
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "rules") as rules,
		mock.patch.object(module, "offers_of", return_value=[]) as offers_of,
		mock.patch.object(module, "withdraw_open") as withdraw,
		mock.patch.object(module, "set_assignment"),
		mock.patch.object(module.settings, "estimate_hours", return_value=1.0),
		mock.patch.object(module, "now_datetime", return_value=SENT),
		mock.patch.object(module, "format_datetime", side_effect=str),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		clock.time.return_value = NOW
		frappe.session.user = "rep@example.com"
		frappe.get_doc.side_effect = lambda values: SimpleNamespace(
			insert=lambda ignore_permissions: (
				made.append(values) or SimpleNamespace(name="OFFER-7", reply_by=values["reply_by"])
			)
		)
		visit = SimpleNamespace(name="TASK-1", add_comment=mock.Mock())
		yield SimpleNamespace(
			frappe=frappe, rules=rules, offers_of=offers_of, withdraw=withdraw, made=made, visit=visit
		)


def test_an_offer_of_the_office_has_the_reply_time_of_the_rule_the_visit_matches(booking):
	booking.rules.rule_for.return_value = Rule(name="Austin rule", reply_days=3)

	offer = module.offer_to(booking.visit, "Bay Gym Techs")

	(values,) = booking.made
	assert values["rule"] == "Austin rule"
	assert values["reply_by"] == datetime(2026, 11, 6, 9, 0)
	assert values["link_expires"] == NOW + 3 * 86400
	assert (values["party"], values["status"], values["offer_number"]) == (
		"Bay Gym Techs",
		"Offered",
		1,
	)
	assert offer.name == "OFFER-7"
	booking.visit.add_comment.assert_called_once_with(
		"Info",
		"rep@example.com booked the visit: Offered to Bay Gym Techs until 2026-11-06 09:00:00 (OFFER-7).",
	)


def test_an_offer_of_the_office_starts_with_the_hours_of_support_settings_unless_it_gives_hours(booking):
	booking.rules.rule_for.return_value = None

	module.offer_to(booking.visit, "Bay Gym Techs")
	module.offer_to(booking.visit, "Bay Gym Techs", 2.5)

	assert [values["estimate_hours"] for values in booking.made] == [1.0, 2.5]


def test_an_offer_of_the_office_names_the_person_who_booked_it_and_a_rules_own_offer_names_none(booking):
	booking.rules.rule_for.return_value = None

	module.offer_to(booking.visit, "Bay Gym Techs")
	module.make_offer(booking.visit, Rule(name="Austin rule"), "Valley Repair", 2)

	assert [values["booked_by"] for values in booking.made] == ["rep@example.com", None]


def test_with_no_matching_rule_the_offer_of_the_office_has_two_days(booking):
	booking.rules.rule_for.return_value = None

	module.offer_to(booking.visit, "Bay Gym Techs")

	(values,) = booking.made
	assert values["rule"] is None
	assert values["reply_by"] == datetime(2026, 11, 5, 9, 0)
	assert values["link_expires"] == NOW + 2 * 86400


def test_an_offer_of_the_office_withdraws_an_open_offer_first_and_counts_the_ones_before(booking):
	booking.rules.rule_for.return_value = None
	booking.offers_of.return_value = [offer_flow.Offer("Valley Repair", offer_flow.WITHDRAWN)]

	module.offer_to(booking.visit, "Bay Gym Techs")

	booking.withdraw.assert_called_once_with("TASK-1", "rep@example.com booked the visit.")
	assert booking.made[0]["offer_number"] == 2


def test_an_offer_of_the_office_counts_as_an_offer_but_a_recorded_booking_does_not():
	rows = [
		Row(party="Valley Repair", status=offer_flow.ACCEPTED, reply_by=None),
		Row(party="Bay Gym Techs", status=offer_flow.DECLINED, reply_by="2026-11-05 09:00:00"),
	]

	def get_all(doctype, filters, fields, order_by):
		return [row for row in rows if filters["reply_by"] != ("is", "set") or row.reply_by]

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.side_effect = get_all
		found = module.offers_of("TASK-1")

	assert [(offer.contractor, offer.status) for offer in found] == [("Bay Gym Techs", offer_flow.DECLINED)]


# What follows an office offer that was declined or ran out


@pytest.fixture
def after():
	"""`advance` of TASK-1, an open visit whose only offer ended. `after.ended` is that offer's status."""
	visit = SimpleNamespace(
		name="TASK-1",
		get=lambda field: {"status": "Open", "contractor": None, "assignment_status": "Offered"}.get(field),
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "rules") as rules,
		mock.patch.object(module, "offers_of") as offers_of,
		mock.patch.object(module.explorer, "contractor_rows") as rows,
		mock.patch.object(module, "make_offer") as make_offer,
		mock.patch.object(module, "needs_person") as needs_person,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.return_value = visit
		rows.return_value = [
			{"supplier": "Bay Gym Techs", "left_out": ""},
			{"supplier": "Valley Repair", "left_out": ""},
		]
		yield SimpleNamespace(
			visit=visit, rules=rules, offers_of=offers_of, make_offer=make_offer, needs_person=needs_person
		)


def ended(status):
	return [offer_flow.Offer("Bay Gym Techs", status, datetime(2026, 11, 5, 9, 0))]


@pytest.mark.parametrize("status", [offer_flow.DECLINED, offer_flow.EXPIRED])
def test_an_office_offer_with_no_rule_that_ended_sends_the_visit_to_a_person(after, status):
	after.rules.rule_for.return_value = None
	after.offers_of.return_value = ended(status)

	assert module.advance("TASK-1") == offer_flow.NEEDS_PERSON

	after.needs_person.assert_called_once()
	after.make_offer.assert_not_called()


@pytest.mark.parametrize("status", [offer_flow.DECLINED, offer_flow.EXPIRED])
def test_an_office_offer_whose_rule_does_not_offer_by_itself_sends_the_visit_to_a_person(after, status):
	after.rules.rule_for.return_value = Rule(
		name="Austin rule", auto_assign=False, after_limit="Next in turn"
	)
	after.offers_of.return_value = ended(status)

	assert module.advance("TASK-1") == offer_flow.NEEDS_PERSON

	after.needs_person.assert_called_once()
	after.make_offer.assert_not_called()


def test_a_declined_office_offer_goes_to_the_rules_next_contractor(after):
	rule = Rule(name="Austin rule", auto_assign=True, after_limit="A person")
	after.rules.rule_for.return_value = rule
	after.offers_of.return_value = ended(offer_flow.DECLINED)

	with mock.patch.object(offer_flow, "may_offer", return_value=True):
		assert module.advance("TASK-1") == offer_flow.OFFER

	after.make_offer.assert_called_once_with(after.visit, rule, "Valley Repair", 2)


def test_an_office_offer_that_ran_out_follows_the_rules_after_limit(after):
	after.offers_of.return_value = ended(offer_flow.EXPIRED)
	with mock.patch.object(offer_flow, "may_offer", return_value=True):
		after.rules.rule_for.return_value = Rule(name="Austin rule", auto_assign=True, after_limit="A person")
		assert module.advance("TASK-1") == offer_flow.NEEDS_PERSON
		after.make_offer.assert_not_called()

		after.rules.rule_for.return_value = Rule(name="Austin rule", auto_assign=True)
		assert module.advance("TASK-1") == offer_flow.OFFER
		after.make_offer.assert_called_once()


# The hours an open offer estimates


def test_the_office_changes_the_hours_of_an_open_offer_within_the_rules_cap(site):
	site.frappe.session.user = "rep@example.com"

	assert module.set_estimate_hours("OFFER-1", "1") == 1
	site.frappe.has_permission.assert_called_once_with("Task", "write", "TASK-1", throw=True)
	site.frappe.db.set_value.assert_called_once_with("Assignment Offer", "OFFER-1", "estimate_hours", 1)
	site.comment.assert_called_once_with(
		"TASK-1", "rep@example.com changed the estimated hours of OFFER-1 to 1."
	)


def test_a_rules_own_offer_cannot_be_given_hours_that_pass_the_rules_cap(site):
	"""$49 + 2 h x $95 is $239, above the $150 of RULE-1."""
	with pytest.raises(Refused, match="2 hours would make the estimate 239, above the 150"):
		module.set_estimate_hours("OFFER-1", 2)

	site.frappe.db.set_value.assert_not_called()


def test_an_offer_a_person_booked_may_go_above_the_rules_cap(site):
	site.offer["booked_by"] = "rep@example.com"

	assert module.set_estimate_hours("OFFER-1", 2) == 2
	site.frappe.db.set_value.assert_called_once_with("Assignment Offer", "OFFER-1", "estimate_hours", 2)


def test_an_offer_with_no_rule_has_no_cap(site):
	site.offer["rule"] = None

	assert module.set_estimate_hours("OFFER-1", 8) == 8


@pytest.mark.parametrize("hours", [0, -1, "0"])
def test_the_estimated_hours_must_be_more_than_nothing(site, hours):
	with pytest.raises(Refused, match="more than 0"):
		module.set_estimate_hours("OFFER-1", hours)

	site.frappe.db.set_value.assert_not_called()


@pytest.mark.parametrize(
	"status", [offer_flow.ACCEPTED, offer_flow.DECLINED, offer_flow.WITHDRAWN, offer_flow.EXPIRED]
)
def test_the_hours_of_an_offer_the_contractor_answered_or_lost_are_not_changed(site, status):
	site.offer["status"] = status

	with pytest.raises(Refused, match="Only an open offer"):
		module.set_estimate_hours("OFFER-1", 1)

	site.frappe.db.set_value.assert_not_called()


def test_hours_are_not_changed_on_an_offer_the_contractor_accepted_while_the_office_waited(site):
	"""The office read OFFER-1 as Offered; the contractor's Accept held the offer's lock and committed first."""
	read = site.frappe.db.get_value.side_effect

	def get_value(doctype, name, fields, as_dict=False, for_update=False):
		if for_update and fields == "status":
			return offer_flow.ACCEPTED
		return read(doctype, name, fields, as_dict=as_dict, for_update=for_update)

	site.frappe.db.get_value.side_effect = get_value

	with pytest.raises(Refused, match="Only an open offer"):
		module.set_estimate_hours("OFFER-1", 1)

	site.frappe.db.set_value.assert_not_called()
	site.comment.assert_not_called()


def test_staff_who_may_not_edit_the_visit_cannot_change_the_hours(site):
	site.frappe.has_permission.side_effect = Denied

	with pytest.raises(Denied):
		module.set_estimate_hours("OFFER-1", 1)

	site.frappe.db.set_value.assert_not_called()


# Then a person


@pytest.fixture
def hand_off():
	"""TASK-1 going on the Needs a Person list. `hand_off.rules` are the Assignment Rules by name, each with its own
	`do_assignment`."""
	visit = SimpleNamespace(name="TASK-1", as_dict=lambda: {"name": "TASK-1", "subject": "Fix belt"})
	person_rule = mock.Mock()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module.dispatcher_rule, "run_dispatcher_rule") as dispatcher,
		mock.patch.object(module, "comment"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.side_effect = lambda doctype, name: visit if doctype == module.TASK else person_rule
		yield SimpleNamespace(frappe=frappe, dispatcher=dispatcher, person_rule=person_rule, visit=visit)


def test_a_rule_that_names_a_person_rule_has_that_rule_pick_the_person(hand_off):
	module.needs_person(
		hand_off.visit, "No other contractor may be offered the visit.", "Visits to the leads"
	)

	hand_off.frappe.get_doc.assert_any_call("Assignment Rule", "Visits to the leads")
	hand_off.person_rule.do_assignment.assert_called_once_with({"name": "TASK-1", "subject": "Fix belt"})
	hand_off.dispatcher.assert_not_called()


def test_a_rule_that_names_no_person_rule_leaves_the_visit_to_the_dispatcher_rule(hand_off):
	module.needs_person(hand_off.visit, "No other contractor may be offered the visit.")

	hand_off.person_rule.do_assignment.assert_not_called()
	hand_off.dispatcher.assert_called_once_with(hand_off.visit)


def test_a_person_rule_that_fails_is_logged_and_the_visit_still_needs_a_person(hand_off):
	hand_off.person_rule.do_assignment.side_effect = IndexError("no users")

	module.needs_person(
		hand_off.visit, "No other contractor may be offered the visit.", "Visits to the leads"
	)

	hand_off.frappe.db.set_value.assert_called_once_with(
		"Task",
		"TASK-1",
		{
			"assignment_status": "Needs a Person",
			"assignment_note": "No other contractor may be offered the visit.",
		},
	)
	hand_off.frappe.log_error.assert_called_once()
