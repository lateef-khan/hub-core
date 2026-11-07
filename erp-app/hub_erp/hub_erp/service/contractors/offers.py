# License: MIT
"""The offers of an "Offer in Turn" Assignment Rule to a Supplier: a visit offered to one contractor at a time
(`offer_flow.py`). This is the party type "Supplier" of `service/offer_rules/runner.py`: its `DOCTYPES`, `PARTY_FIELD`,
`STEPS`, `validate_rule`, `start` and `expire_offers`.

- A saved visit with no contractor, not started and not finished, whose rule offers by itself (`start`, from the
  runner's `on_update`), is offered in a merged job (`shared/merged_jobs.py`) after the save (`advance`). Frappe does not
  run the rule on a save (`offer_rules/offer_rule.py`), so a visit's ToDos do not stop it.
- The offer is an Assignment Offer to the best-ranked contractor the rule may offer it to (the Contractor Explorer's
  ranking, the steps of the rule). The record is the channel: the contractor answers in Field Service (`offer_portal.py`),
  staff who reach the contractor answer with its Accept and Decline buttons (`answer_by_staff`), and the Notification "New
  contractor offer" (`offer_notification.py`), once a company turns it on, emails the contractor signed Accept and Decline
  links (`offer_link.py`). This code sends no email.
- Accept makes the contractor's Purchase Order first (`purchase_order.py`), then writes the contractor on the visit, and the Notification "Contractor job accepted", once a company turns it on, emails the contractor the job.
  Decline sends the visit to the next contractor. Every way of answering goes through `answer`.
- Each hour, an offer past its reply time expires (`expire_offers`), and the visit goes to the next contractor, or to a
  person when the rule says so.
- After the rule's most offers, or with no contractor left, the visit goes on the Needs a Person list: its Contractor
  Assignment is "Needs a Person", with why in its Assignment Note. The rule's "Then a Person" Assignment Rule, when it
  names one, picks the person and makes the ToDo (`hand_to_person`); else the dispatcher rule does (`dispatcher_rule.py`).
  A person offers it to a contractor with Book visit
  (`api.book_visit`, `offer_to`), which withdraws an open offer. The offer has the reply time of the rule the visit
  matches, and with no rule 2 days. After it: `auto_assign` off or no rule, back to a person; `auto_assign` on, the
  rule's `after_limit` decides. A person may also withdraw an open offer by hand
  (`withdraw_by_staff`); the visit then needs a person.
- A visit saved with a new contractor (its form) records an Accepted offer to it (`record_booking`), so every contractor
  that was given the job has an Accepted offer, however it got the job.
"""

import time

import frappe
from frappe import _
from frappe.utils import cint, flt, format_datetime, get_datetime, now_datetime

from hub_erp.service.contractors import (
	assignment_rule,
	dispatcher_rule,
	explorer,
	offer_flow,
	purchase_order,
	ranking,
	rules,
	settings,
)
from hub_erp.service.contractors.custom_fields import ACCEPTED, BOOKED, NEEDS_PERSON, OFFERED
from hub_erp.service.offer_rules import runner
from hub_erp.service.offer_rules.names import OFFER, RULE, SUPPLIER
from hub_erp.shared.merged_jobs import run_soon

TASK = "Task"
# The party type's code for `offer_rules/runner.py`: a contractor is offered visits, and an Accept writes it in the
# visit's Contractor. A new rule ranks with every step.
DOCTYPES = (TASK,)
PARTY_FIELD = "contractor"
STEPS = ranking.STEPS
JOB = "hub_erp.service.contractors.offers.advance_visit"
# What an Accept reads of the visit: its state, and what its Purchase Order takes (`purchase_order.order_values`).
VISIT_FIELDS = ["name", "contractor", "status", "company", "project", "exp_start_date", "exp_end_date"]
FINISHED = ("Completed", "Cancelled")
# A visit is a Task that serves a claim or a schedule row; other Tasks are not jobs for a contractor.
VISIT_LINKS = ("warranty_claim", "maintenance_schedule_detail")


def validate_rule(rule) -> None:
	"""An offer rule to a Supplier, as `offer_rules/offer_rule.py` checks it."""
	if rule.offer_by_itself and not (rule.offer_preferred or rule.offer_others):
		frappe.throw(_("Offer the visit to a preferred contractor, to the other contractors, or to both."))


def start(doc) -> None:
	"""A visit that may be offered, whose rule offers by itself, is offered after the save commits."""
	if not may_start(doc):
		return
	rule = rules.rule_for(doc)
	if rule and rule.auto_assign:
		run_soon(JOB, [doc.name], "short")


def on_task_update(doc, method=None) -> None:
	"""Task `on_update`: a visit that got a contractor or is finished another way withdraws its open offers and leaves
	the offers and the Needs a Person list. A visit saved with a new contractor records the booking. A visit out of Needs a
	Person has the ToDos of the "Then a Person" rules closed. Starting the offers is `start`."""
	if doc.get("contractor") and doc.has_value_changed("contractor"):
		record_booking(doc.name, doc.get("contractor"))

	left = leaving_note(doc)
	if left:
		# A cancelled visit has no contractor to keep an order.
		holder = None if doc.get("status") == "Cancelled" else doc.get("contractor")
		purchase_order.release(doc.name, holder, left)

	note = closed_note(doc)
	if note:
		withdraw_open(doc.name, note)
		if doc.get("assignment_status") in (OFFERED, NEEDS_PERSON):
			# A person gave it a contractor, or it ended with none. Blank keeps a closed visit off both lists.
			doc.db_set(
				{"assignment_status": BOOKED if doc.get("contractor") else None, "assignment_note": note}
			)
	if doc.get("assignment_status") != NEEDS_PERSON:
		# Frappe does not run the dispatcher rule on a save (`dispatcher_rule.py`), so a visit that does not need a person
		# any more has the rule's ToDo closed here.
		dispatcher_rule.close_dispatcher_todos(doc)
		close_person_todos(doc.name)


def may_start(doc) -> bool:
	return (
		not doc.get("contractor")
		and not doc.get("assignment_status")
		and doc.get("status") not in FINISHED
		and any(doc.get(field) for field in VISIT_LINKS)
	)


def leaving_note(visit) -> str | None:
	"""Why a contractor that accepted the visit may no longer have it, when the save just did that: it was cancelled, or its
	contractor was changed or cleared. None otherwise, so a visit saved again is not released again."""
	if visit.get("status") == "Cancelled" and visit.has_value_changed("status"):
		return _("The visit is Cancelled.")
	if visit.has_value_changed("contractor"):
		if visit.get("contractor"):
			return _("The visit was given to {0}.").format(visit.get("contractor"))
		return _("The visit has no contractor any more.")
	return None


def closed_note(visit) -> str | None:
	"""Why the visit's open offers may not be answered any more, or None while they may."""
	if visit.get("contractor"):
		return _("The visit was given to {0}.").format(visit.get("contractor"))
	if visit.get("status") in FINISHED:
		return _("The visit is {0}.").format(visit.get("status"))
	return None


def advance_visit(task: str, notes: list[str]) -> None:
	"""The merged job's work for one visit."""
	advance(task)


def advance(task: str) -> str:
	"""Moves the visit one step: an offer to the next contractor, the Needs a Person list, or nothing while it waits.
	Returns the step taken (`offer_flow`)."""
	frappe.db.get_value(TASK, task, "name", for_update=True)
	visit = frappe.get_doc(TASK, task)
	if visit.get("contractor") or visit.get("status") in FINISHED:
		return offer_flow.DONE
	if visit.get("assignment_status") in (ACCEPTED, NEEDS_PERSON, BOOKED):
		return offer_flow.DONE
	made = offers_of(task)
	rule = rules.rule_for(visit)
	if not rule or not rule.auto_assign:
		if made and not any(offer.status == offer_flow.OFFERED for offer in made):
			needs_person(
				visit,
				_("No assignment rule offers this visit by itself any more."),
				rule.person_rule if rule else "",
			)
			return offer_flow.NEEDS_PERSON
		return offer_flow.WAIT if made else offer_flow.DONE
	rows = [
		row for row in explorer.contractor_rows(rules.filters_of(visit), rule.steps) if not row["left_out"]
	]
	step = offer_flow.next_step(rule, rows, made)
	if step.action == offer_flow.OFFER:
		make_offer(visit, rule, step.contractor, len(made) + 1)
	elif step.action == offer_flow.NEEDS_PERSON:
		needs_person(visit, reason_text(step.reason, rule), rule.person_rule)
	return step.action


def offers_of(task: str) -> list[offer_flow.Offer]:
	"""The offers made for the visit, by a rule or by a person (`offer_to`): each has a reply time. A booking
	(`record_booking`) has none: it is not an offer to count."""
	return [
		offer_flow.Offer(row.party, row.status, get_datetime(row.reply_by) if row.reply_by else None)
		for row in frappe.get_all(
			OFFER,
			filters={
				"reference_doctype": TASK,
				"reference_name": task,
				"party_type": SUPPLIER,
				"reply_by": ("is", "set"),
			},
			fields=["party", "status", "reply_by"],
			order_by="creation asc",
		)
	]


def reason_text(reason: str, rule) -> str:
	if reason == offer_flow.NO_REPLY:
		return _("The contractor did not reply in time, and rule {0} sends such a visit to a person.").format(
			rule.name
		)
	if reason == offer_flow.MOST_OFFERS:
		return _("{0} contractors were offered the visit and none took it.").format(rule.max_offers)
	return _("No other contractor may be offered the visit by rule {0}.").format(rule.name)


def make_offer(
	visit, rule, contractor: str, number: int, booked_by: str | None = None, hours: float | None = None
):
	"""Offers the visit to `contractor` with the reply time of `rule`. `booked_by`: the person who chose the contractor
	(Book visit); a rule's own offer has none. `hours`: the hours the offer estimates, else those of Support Settings."""
	sent = now_datetime()
	# The signed links expire with the offer: the same reply time, as a unix time.
	expires = int(time.time() + rule.reply_days * 24 * 60 * 60)
	offer = frappe.get_doc(
		{
			"doctype": OFFER,
			"reference_doctype": TASK,
			"reference_name": visit.name,
			"party_type": SUPPLIER,
			"party": contractor,
			"rule": rule.name or None,
			"status": offer_flow.OFFERED,
			"offer_number": number,
			"sent_on": sent,
			"reply_by": offer_flow.reply_by(sent, rule),
			"link_expires": expires,
			"estimate_hours": hours or settings.estimate_hours(),
			"booked_by": booked_by,
		}
	).insert(ignore_permissions=True)
	set_assignment(visit.name, OFFERED, None)
	text = _("Offered to {0} until {1} ({2}).").format(
		contractor, format_datetime(offer.reply_by), offer.name
	)
	if booked_by:
		text = _("{0} booked the visit: {1}").format(booked_by, text)
	visit.add_comment("Info", text)
	return offer


def offer_to(visit, contractor: str, hours: float | None = None):
	"""Book visit: a person offers the visit to `contractor`. An open offer is withdrawn first. The offer has the reply time
	of the rule the visit matches, and, with no rule, the default one. After a Decline or an expired offer (`advance`): with
	a rule whose `auto_assign` is off, or with no rule, the visit goes back to a person (Needs a Person); with a rule whose
	`auto_assign` is on, the rule's `after_limit` decides. `hours`: the hours it estimates (the default of Support Settings
	when none). The rule's cap on the estimate does not bind it: a person chose the contractor. Returns the offer."""
	rule = rules.rule_for(visit) or assignment_rule.Rule(name="")
	withdraw_open(visit.name, _("{0} booked the visit.").format(frappe.session.user))
	return make_offer(
		visit, rule, contractor, len(offers_of(visit.name)) + 1, booked_by=frappe.session.user, hours=hours
	)


@frappe.whitelist(methods=["POST"])
def answer_by_staff(offer: str, accepted: int | str) -> str:
	"""The Accept and Decline buttons of a contractor's Assignment Offer, for staff who heard the contractor's answer another way. The
	same checks as a link: the offer must still be Offered and before its reply time. Needs write on the visit."""
	values = open_values(offer)
	frappe.has_permission(values.reference_doctype, "write", values.reference_name, throw=True)
	return answer_checked(offer, values, bool(cint(accepted)))


def open_values(offer: str):
	values = frappe.db.get_value(
		OFFER,
		offer,
		[
			"status",
			"link_expires",
			"reference_doctype",
			"reference_name",
			"party",
			"rule",
			"booked_by",
		],
		as_dict=True,
	)
	if not values:
		frappe.throw(_("Assignment Offer {0} is not there.").format(offer), frappe.DoesNotExistError)
	return values


def answer_checked(offer: str, values, accepted: bool, note: str | None = None) -> str:
	"""Answers the offer when a link could: it is Offered and before its reply time, and its visit is still open.
	Otherwise says why not and changes nothing. Returns the offer's new status."""
	state = offer_flow.link_state(True, values.status, cint(values.link_expires), time.time())
	if state == offer_flow.LINK_OK:
		try:
			answered = answer(offer, accepted, note)
		except purchase_order.CannotAcceptOnline as refusal:
			# The class is the name the Field Service page reads (`exc_type`) to show this sentence.
			frappe.throw(str(refusal), purchase_order.CannotAcceptOnline)
		if not answered:
			status = frappe.db.get_value(OFFER, offer, "status")
			state = offer_flow.link_state(True, status, cint(values.link_expires), time.time())
	if state != offer_flow.LINK_OK:
		frappe.throw(staff_refusal(state))
	return frappe.db.get_value(OFFER, offer, "status")


@frappe.whitelist(methods=["POST"])
def withdraw_by_staff(offer: str) -> str:
	"""The Withdraw button of a contractor's open Assignment Offer: the office takes the offer back. The visit goes on the
	Needs a Person list. Needs write on the visit."""
	values = open_values(offer)
	frappe.has_permission(values.reference_doctype, "write", values.reference_name, throw=True)
	if values.status != offer_flow.OFFERED:
		frappe.throw(_("Only an open offer can be withdrawn."))
	note = _("{0} withdrew the offer.").format(frappe.session.user)
	frappe.db.set_value(OFFER, offer, {"status": offer_flow.WITHDRAWN, "note": note})
	needs_person(frappe.get_doc(TASK, values.reference_name), note, person_rule_of(values.rule))
	return offer_flow.WITHDRAWN


@frappe.whitelist(methods=["POST"])
def set_estimate_hours(offer: str, hours: float | str) -> float:
	"""The office changes the hours an open offer estimates for the visit, before the contractor answers. They are the hours
	of the pay the contractor sees and of the Purchase Order, and count for the hourly pay types only. A rule's own offer
	may not go above the rule's `max_estimate`; one a person booked may. Needs write on the visit."""
	values = open_values(offer)
	frappe.has_permission(values.reference_doctype, "write", values.reference_name, throw=True)
	if frappe.db.get_value(OFFER, offer, "status", for_update=True) != offer_flow.OFFERED:
		frappe.throw(_("Only an open offer can be changed."))

	hours = flt(hours)
	rule = rules.named_rule(values.rule) if values.rule else None
	cap = rule.steps.max_estimate if rule and rule.steps.use_price else 0.0
	estimate = explorer.priced_contractor(values.party, hours)[1]["estimate"] if hours > 0 else None
	problem = offer_flow.hours_problem(hours, estimate, cap, bool(values.booked_by))
	if problem == offer_flow.NO_HOURS:
		frappe.throw(_("The estimated hours must be more than 0."))
	if problem == offer_flow.ABOVE_CAP:
		frappe.throw(
			_(
				"{0} hours would make the estimate {1}, above the {2} that rule {3} offers by itself. Book the visit yourself to go above it."
			).format(f"{hours:g}", f"{estimate:g}", f"{cap:g}", values.rule)
		)

	frappe.db.set_value(OFFER, offer, "estimate_hours", hours)
	comment(
		values.reference_name,
		_("{0} changed the estimated hours of {1} to {2}.").format(frappe.session.user, offer, f"{hours:g}"),
	)

	return hours


def staff_refusal(state: str) -> str:
	if state == offer_flow.LINK_EXPIRED:
		return _("The time to answer this offer has passed.")
	if state == offer_flow.LINK_CLOSED:
		return _("This offer is closed: the visit was booked or closed another way.")
	return _("This offer was already answered.")


def answer(offer_name: str, accepted: bool, note: str | None = None) -> bool:
	"""Accepts or declines an offer still open; `note` is kept in the offer. Returns False, and changes nothing on the
	visit, when it is not open any more, or when its visit already has a contractor or is finished; such an offer is
	withdrawn. The offer is saved, not written under the hood, so a Notification on an Assignment Offer sees the answer."""
	status = frappe.db.get_value(OFFER, offer_name, "status", for_update=True)
	if status != offer_flow.OFFERED:
		return False
	offer = frappe.get_doc(OFFER, offer_name)
	visit = frappe.db.get_value(TASK, offer.reference_name, VISIT_FIELDS, as_dict=True, for_update=True)
	closed = closed_note(visit)
	if closed:
		withdraw_open(visit.name, closed)
		return False
	if accepted:
		# The order comes first, so an Accept that cannot be ordered writes nothing of the Accept (see `purchase_order.py`).
		offer.purchase_order = order_for(offer, visit)
	offer.status = offer_flow.ACCEPTED if accepted else offer_flow.DECLINED
	offer.replied_on = now_datetime()
	if note:
		offer.note = note
	offer.save(ignore_permissions=True)
	task = offer.reference_name
	if accepted:
		frappe.db.set_value(
			TASK,
			task,
			{
				PARTY_FIELD: offer.party,
				"no_contractor_reason": None,
				"assignment_status": ACCEPTED,
				"assignment_note": None,
			},
		)
		comment(task, _("{0} accepted the visit ({1}).").format(offer.party, offer.name))
		comment(
			task,
			_("Purchase Order {0} was made for {1}, who accepted the visit ({2}).").format(
				offer.purchase_order, offer.party, offer.name
			),
		)
	else:
		text = _("{0} declined the visit ({1}).").format(offer.party, offer.name)
		comment(task, f"{text} {note}" if note else text)
		advance(task)
	return True


def order_for(offer, visit) -> str:
	"""The Purchase Order of an Accept, made and submitted (`purchase_order.place`). With no price to order the Accept is
	refused: the offer is Withdrawn, the visit goes on the Needs a Person list, and `CannotAcceptOnline` is raised."""
	values = purchase_order.order_values(offer.party, visit, hours_of(offer))
	if values is None:
		refuse_online(offer, visit)

	return purchase_order.place(values)


def refuse_online(offer, visit) -> None:
	note = _("{0} could not accept the visit: it has no price to order for its pay type.").format(offer.party)
	frappe.db.set_value(OFFER, offer.name, {"status": offer_flow.WITHDRAWN, "note": note})
	needs_person(visit, note, person_rule_of(offer.rule))
	# The refusal is an error, and an error rolls the request back; the move to a person must stay.
	frappe.db.commit()
	raise purchase_order.CannotAcceptOnline(purchase_order.cannot_accept_text())


def hours_of(offer) -> float:
	"""The hours the offer estimates for the visit; an offer made before they were kept counts the default."""
	return flt(offer.estimate_hours) or settings.estimate_hours()


def expire_offers() -> None:
	"""The hourly job (`offer_rules/runner.py`): each contractor's open offer past its reply time expires, and its visit
	moves on. One visit that fails is logged and leaves the others alone."""
	for row in frappe.get_all(
		OFFER,
		filters={"status": offer_flow.OFFERED, "party_type": SUPPLIER, "reply_by": ["<=", now_datetime()]},
		fields=["name", "reference_name", "party"],
	):
		try:
			if frappe.db.get_value(OFFER, row.name, "status", for_update=True) != offer_flow.OFFERED:
				continue
			frappe.db.set_value(OFFER, row.name, "status", offer_flow.EXPIRED)
			comment(row.reference_name, _("{0} did not reply in time ({1}).").format(row.party, row.name))
			advance(row.reference_name)
			# Each visit's step stands even when a later one fails.
			frappe.db.commit()
		except Exception:  # noqa: BLE001 - see the docstring
			frappe.db.rollback()
			frappe.log_error(title=f"Assignment Offer {row.name} could not expire")


def withdraw_open(task: str, note: str) -> None:
	"""Withdraws the visit's open offers, so their links say the visit was booked or closed another way."""
	for name in frappe.get_all(
		OFFER,
		filters={
			"reference_doctype": TASK,
			"reference_name": task,
			"party_type": SUPPLIER,
			"status": offer_flow.OFFERED,
		},
		pluck="name",
	):
		frappe.db.set_value(OFFER, name, {"status": offer_flow.WITHDRAWN, "note": note})


def record_booking(task: str, contractor: str) -> None:
	"""A person gives the job to `contractor` on the visit's form, as an Accept does: an Accepted offer, one per contractor
	and visit. The
	contractor's Field Service reads it to show the job as Cancelled once the office gives it to someone else."""
	if frappe.db.exists(
		OFFER,
		{
			"reference_doctype": TASK,
			"reference_name": task,
			"party_type": SUPPLIER,
			"party": contractor,
			"status": offer_flow.ACCEPTED,
		},
	):
		return

	booked = now_datetime()
	frappe.get_doc(
		{
			"doctype": OFFER,
			"reference_doctype": TASK,
			"reference_name": task,
			"party_type": SUPPLIER,
			"party": contractor,
			"status": offer_flow.ACCEPTED,
			"sent_on": booked,
			"replied_on": booked,
			"note": _("{0} booked the visit.").format(frappe.session.user),
		}
	).insert(ignore_permissions=True)


def needs_person(visit, note: str, person_rule: str = "") -> None:
	"""The visit goes on the Needs a Person list. `person_rule`: the offer rule's "Then a Person" Assignment Rule, which
	then gives it to a person; blank: the dispatcher rule does."""
	set_assignment(visit.name, NEEDS_PERSON, note, person_rule)
	comment(visit.name, _("Needs a person: {0}").format(note))


def set_assignment(task: str, status: str, note: str | None, person_rule: str = "") -> None:
	frappe.db.set_value(TASK, task, {"assignment_status": status, "assignment_note": note})

	visit = frappe.get_doc(TASK, task)
	if status == NEEDS_PERSON and person_rule:
		hand_to_person(visit, person_rule)
	else:
		dispatcher_rule.run_dispatcher_rule(visit)
	if status != NEEDS_PERSON:
		close_person_todos(task)


def person_rule_of(rule: str | None) -> str:
	"""The "Then a Person" Assignment Rule of the offer rule named `rule`, or blank."""
	return (frappe.db.get_value(RULE, rule, "offer_person_rule") if rule else None) or ""


def hand_to_person(visit, person_rule: str) -> None:
	"""Frappe's own `do_assignment` of the "Then a Person" rule picks the person, makes the ToDo and sends the email. It
	does not look at `disabled`, so the rule stays turned off and Frappe never runs it on a save. It cancels the visit's
	other ToDos first; a visit that needs a person has none of a technician. A hand-off that fails is logged: the move to
	Needs a Person stands."""
	try:
		frappe.get_doc(RULE, person_rule).do_assignment(visit.as_dict())
	except Exception:  # noqa: BLE001 - see the docstring
		frappe.log_error(title=f"Assignment Rule {person_rule} could not give visit {visit.name} to a person")


def close_person_todos(task: str) -> None:
	"""Closes the visit's open ToDos that a "Then a Person" rule of the offer rules made. Another ToDo, a technician's or
	one a person made, stays as it is."""
	names = runner.offer_rules(TASK)
	person_rules = (
		frappe.get_all(
			RULE,
			filters={"name": ("in", names), "offer_person_rule": ("is", "set")},
			pluck="offer_person_rule",
			distinct=True,
		)
		if names
		else []
	)
	if not person_rules:
		return

	for name in frappe.get_all(
		"ToDo",
		filters={
			"reference_type": TASK,
			"reference_name": task,
			"assignment_rule": ("in", sorted(person_rules)),
			"status": "Open",
		},
		pluck="name",
	):
		todo = frappe.get_doc("ToDo", name)
		todo.status = "Closed"
		todo.save(ignore_permissions=True)


def comment(task: str, text: str) -> None:
	frappe.get_doc(TASK, task).add_comment("Info", text)


def task_dashboard(data):
	"""The `override_doctype_dashboards` hook of Task: its Connections list the visit's Assignment Offers."""
	data.setdefault("transactions", []).append({"label": _("Contractor"), "items": [OFFER]})
	data.setdefault("non_standard_fieldnames", {})[OFFER] = "reference_name"
	return data
