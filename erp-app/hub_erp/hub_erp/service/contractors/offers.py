# License: MIT
"""The offers of an assignment rule: a visit offered to one contractor at a time (`offer_flow.py`).

- A saved visit with no contractor, not started and not finished, whose rule offers by itself (Task `on_update`), is
  offered in a background job after the save (`advance`).
- The offer is a Contractor Offer to the best-ranked contractor the rule may offer it to (the Contractor Explorer's
  ranking, the steps of the rule). The record is the channel: the contractor answers in Field Service (`offer_portal.py`),
  staff who reach the contractor answer with its Accept and Decline buttons (`answer_by_staff`), and the Notification "New
  contractor offer" (`offer_notification.py`), once a company turns it on, emails the contractor signed Accept and Decline
  links (`offer_link.py`). This code sends no email.
- Accept writes the contractor on the visit, and the Notification "Contractor job accepted", once a company turns it on, emails the contractor the job.
  Decline sends the visit to the next contractor. Every way of answering goes through `answer`.
- Each hour, an offer past its reply time expires (`expire_offers`), and the visit goes to the next contractor, or to a
  person when the rule says so.
- After the rule's most offers, or with no contractor left, the visit goes on the Needs a Person list: its Contractor
  Assignment is "Needs a Person", with why in its Assignment Note. A person offers it to a contractor with Book visit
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
from frappe.utils import cint, format_datetime, get_datetime, now_datetime

from hub_erp.service.contractors import assignment_rule, explorer, offer_flow, rules
from hub_erp.service.contractors.custom_fields import ACCEPTED, BOOKED, NEEDS_PERSON, OFFERED

OFFER = "Contractor Offer"
TASK = "Task"
FINISHED = ("Completed", "Cancelled")
# A visit is a Task that serves a claim or a schedule row; other Tasks are not jobs for a contractor.
VISIT_LINKS = ("warranty_claim", "maintenance_schedule_detail")


def on_task_update(doc, method=None) -> None:
	"""Task `on_update`: a visit that got a contractor or is finished another way withdraws its open offers and leaves
	the offers and the Needs a Person list; a visit that may be offered is offered after the save commits. A visit saved
	with a new contractor records the booking."""
	if doc.get("contractor") and doc.has_value_changed("contractor"):
		record_booking(doc.name, doc.get("contractor"))

	note = closed_note(doc)
	if note:
		withdraw_open(doc.name, note)
		if doc.get("assignment_status") in (OFFERED, NEEDS_PERSON):
			# A person gave it a contractor, or it ended with none. Blank keeps a closed visit off both lists.
			doc.db_set(
				{"assignment_status": BOOKED if doc.get("contractor") else None, "assignment_note": note}
			)
	if not may_start(doc):
		return
	rule = rules.rule_for(doc)
	if rule and rule.auto_assign:
		frappe.enqueue(
			"hub_erp.service.contractors.offers.advance",
			task=doc.name,
			queue="short",
			enqueue_after_commit=True,
		)


def may_start(doc) -> bool:
	return (
		not doc.get("contractor")
		and not doc.get("assignment_status")
		and doc.get("status") not in FINISHED
		and any(doc.get(field) for field in VISIT_LINKS)
	)


def closed_note(visit) -> str | None:
	"""Why the visit's open offers may not be answered any more, or None while they may."""
	if visit.get("contractor"):
		return _("The visit was given to {0}.").format(visit.get("contractor"))
	if visit.get("status") in FINISHED:
		return _("The visit is {0}.").format(visit.get("status"))
	return None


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
			needs_person(visit, _("No assignment rule offers this visit by itself any more."))
			return offer_flow.NEEDS_PERSON
		return offer_flow.WAIT if made else offer_flow.DONE
	rows = [
		row for row in explorer.contractor_rows(rules.filters_of(visit), rule.steps) if not row["left_out"]
	]
	step = offer_flow.next_step(rule, rows, made)
	if step.action == offer_flow.OFFER:
		make_offer(visit, rule, step.contractor, len(made) + 1)
	elif step.action == offer_flow.NEEDS_PERSON:
		needs_person(visit, reason_text(step.reason, rule))
	return step.action


def offers_of(task: str) -> list[offer_flow.Offer]:
	"""The offers made for the visit, by a rule or by a person (`offer_to`): each has a reply time. A booking
	(`record_booking`) has none: it is not an offer to count."""
	return [
		offer_flow.Offer(row.contractor, row.status, get_datetime(row.reply_by) if row.reply_by else None)
		for row in frappe.get_all(
			OFFER,
			filters={"reference_doctype": TASK, "reference_name": task, "reply_by": ("is", "set")},
			fields=["contractor", "status", "reply_by"],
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


def make_offer(visit, rule, contractor: str, number: int, booked_by: str | None = None):
	"""Offers the visit to `contractor` with the reply time of `rule`. `booked_by`: the person who chose the contractor
	(Book visit); a rule's own offer has none."""
	sent = now_datetime()
	# The signed links expire with the offer: the same reply time, as a unix time.
	expires = int(time.time() + rule.reply_days * 24 * 60 * 60)
	offer = frappe.get_doc(
		{
			"doctype": OFFER,
			"reference_doctype": TASK,
			"reference_name": visit.name,
			"contractor": contractor,
			"rule": rule.name or None,
			"status": offer_flow.OFFERED,
			"offer_number": number,
			"sent_on": sent,
			"reply_by": offer_flow.reply_by(sent, rule),
			"link_expires": expires,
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


def offer_to(visit, contractor: str):
	"""Book visit: a person offers the visit to `contractor`. An open offer is withdrawn first. The offer has the reply time
	of the rule the visit matches, and, with no rule, the default one. After a Decline or an expired offer (`advance`): with
	a rule whose `auto_assign` is off, or with no rule, the visit goes back to a person (Needs a Person); with a rule whose
	`auto_assign` is on, the rule's `after_limit` decides. Returns the offer."""
	rule = rules.rule_for(visit) or assignment_rule.Rule(name="")
	withdraw_open(visit.name, _("{0} booked the visit.").format(frappe.session.user))
	return make_offer(visit, rule, contractor, len(offers_of(visit.name)) + 1, booked_by=frappe.session.user)


@frappe.whitelist(methods=["POST"])
def answer_by_staff(offer: str, accepted: int | str) -> str:
	"""The Accept and Decline buttons of a Contractor Offer, for staff who heard the contractor's answer another way. The
	same checks as a link: the offer must still be Offered and before its reply time. Needs write on the visit."""
	values = open_values(offer)
	frappe.has_permission(values.reference_doctype, "write", values.reference_name, throw=True)
	return answer_checked(offer, values, bool(cint(accepted)))


def open_values(offer: str):
	values = frappe.db.get_value(
		OFFER, offer, ["status", "link_expires", "reference_doctype", "reference_name"], as_dict=True
	)
	if not values:
		frappe.throw(_("Contractor Offer {0} is not there.").format(offer), frappe.DoesNotExistError)
	return values


def answer_checked(offer: str, values, accepted: bool, note: str | None = None) -> str:
	"""Answers the offer when a link could: it is Offered and before its reply time, and its visit is still open.
	Otherwise says why not and changes nothing. Returns the offer's new status."""
	state = offer_flow.link_state(True, values.status, cint(values.link_expires), time.time())
	if state == offer_flow.LINK_OK and not answer(offer, accepted, note):
		status = frappe.db.get_value(OFFER, offer, "status")
		state = offer_flow.link_state(True, status, cint(values.link_expires), time.time())
	if state != offer_flow.LINK_OK:
		frappe.throw(staff_refusal(state))
	return frappe.db.get_value(OFFER, offer, "status")


@frappe.whitelist(methods=["POST"])
def withdraw_by_staff(offer: str) -> str:
	"""The Withdraw button of an open Contractor Offer: the office takes the offer back. The visit goes on the Needs a
	Person list. Needs write on the visit."""
	values = open_values(offer)
	frappe.has_permission(values.reference_doctype, "write", values.reference_name, throw=True)
	if values.status != offer_flow.OFFERED:
		frappe.throw(_("Only an open offer can be withdrawn."))
	note = _("{0} withdrew the offer.").format(frappe.session.user)
	frappe.db.set_value(OFFER, offer, {"status": offer_flow.WITHDRAWN, "note": note})
	needs_person(frappe.get_doc(TASK, values.reference_name), note)
	return offer_flow.WITHDRAWN


def staff_refusal(state: str) -> str:
	if state == offer_flow.LINK_EXPIRED:
		return _("The time to answer this offer has passed.")
	if state == offer_flow.LINK_CLOSED:
		return _("This offer is closed: the visit was booked or closed another way.")
	return _("This offer was already answered.")


def answer(offer_name: str, accepted: bool, note: str | None = None) -> bool:
	"""Accepts or declines an offer still open; `note` is kept in the offer. Returns False, and changes nothing on the
	visit, when it is not open any more, or when its visit already has a contractor or is finished; such an offer is
	withdrawn. The offer is saved, not written under the hood, so a Notification on a Contractor Offer sees the answer."""
	status = frappe.db.get_value(OFFER, offer_name, "status", for_update=True)
	if status != offer_flow.OFFERED:
		return False
	offer = frappe.get_doc(OFFER, offer_name)
	visit = frappe.db.get_value(
		TASK, offer.reference_name, ["name", "contractor", "status"], as_dict=True, for_update=True
	)
	closed = closed_note(visit)
	if closed:
		withdraw_open(visit.name, closed)
		return False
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
				"contractor": offer.contractor,
				"no_contractor_reason": None,
				"assignment_status": ACCEPTED,
				"assignment_note": None,
			},
		)
		comment(task, _("{0} accepted the visit ({1}).").format(offer.contractor, offer.name))
	else:
		text = _("{0} declined the visit ({1}).").format(offer.contractor, offer.name)
		comment(task, f"{text} {note}" if note else text)
		advance(task)
	return True


def expire_offers() -> None:
	"""The hourly job: each open offer past its reply time expires, and its visit moves on. One visit that fails is
	logged and leaves the others alone."""
	for row in frappe.get_all(
		OFFER,
		filters={"status": offer_flow.OFFERED, "reply_by": ["<=", now_datetime()]},
		fields=["name", "reference_name", "contractor"],
	):
		try:
			if frappe.db.get_value(OFFER, row.name, "status", for_update=True) != offer_flow.OFFERED:
				continue
			frappe.db.set_value(OFFER, row.name, "status", offer_flow.EXPIRED)
			comment(
				row.reference_name, _("{0} did not reply in time ({1}).").format(row.contractor, row.name)
			)
			advance(row.reference_name)
			# Each visit's step stands even when a later one fails.
			frappe.db.commit()
		except Exception:  # noqa: BLE001 - see the docstring
			frappe.db.rollback()
			frappe.log_error(title=f"Contractor offer {row.name} could not expire")


def withdraw_open(task: str, note: str) -> None:
	"""Withdraws the visit's open offers, so their links say the visit was booked or closed another way."""
	for name in frappe.get_all(
		OFFER,
		filters={"reference_doctype": TASK, "reference_name": task, "status": offer_flow.OFFERED},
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
			"contractor": contractor,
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
			"contractor": contractor,
			"status": offer_flow.ACCEPTED,
			"sent_on": booked,
			"replied_on": booked,
			"note": _("{0} booked the visit.").format(frappe.session.user),
		}
	).insert(ignore_permissions=True)


def needs_person(visit, note: str) -> None:
	set_assignment(visit.name, NEEDS_PERSON, note)
	comment(visit.name, _("Needs a person: {0}").format(note))


def set_assignment(task: str, status: str, note: str | None) -> None:
	frappe.db.set_value(TASK, task, {"assignment_status": status, "assignment_note": note})


def comment(task: str, text: str) -> None:
	frappe.get_doc(TASK, task).add_comment("Info", text)


def task_dashboard(data):
	"""The `override_doctype_dashboards` hook of Task: its Connections list the visit's Contractor Offers."""
	data.setdefault("transactions", []).append({"label": _("Contractor"), "items": [OFFER]})
	data.setdefault("non_standard_fieldnames", {})[OFFER] = "reference_name"
	return data
