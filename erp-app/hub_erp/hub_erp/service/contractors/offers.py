# License: MIT
"""The offers of an assignment rule: a visit offered by email to one contractor at a time (`offer_flow.py`).

- A saved visit with no contractor, not started and not finished, whose rule offers by itself (Task `on_update`), is
  offered in a background job after the save (`advance`).
- The offer goes to the best-ranked contractor the rule may offer it to (the Contractor Explorer's ranking, the steps of
  the rule), by email to its Email for Job Requests, with signed Accept and Decline links (`offer_link.py`).
- Accept writes the contractor on the visit. Decline sends the visit to the next contractor.
- Each hour, an offer past its reply time expires (`expire_offers`), and the visit goes to the next contractor, or to a
  person when the rule says so.
- After the rule's most offers, or with no contractor left, the visit goes on the Needs a Person list: its Contractor
  Assignment is "Needs a Person", with why in its Assignment Note. A person books it with Book visit, which withdraws an
  open offer (`api.book_visit`).
"""

import time

import frappe
from frappe import _
from frappe.email.doctype.email_template.email_template import get_email_template
from frappe.utils import format_datetime, get_datetime, now_datetime

from hub_erp.service.contractors import explorer, offer_flow, offer_link, rules, settings
from hub_erp.service.contractors.custom_fields import ACCEPTED, BOOKED, NEEDS_PERSON, OFFERED

OFFER = "Contractor Offer"
TASK = "Task"
SUPPLIER = "Supplier"
FINISHED = ("Completed", "Cancelled")
# A visit is a Task that serves a claim or a schedule row; other Tasks are not jobs for a contractor.
VISIT_LINKS = ("warranty_claim", "maintenance_schedule_detail")


def on_task_update(doc, method=None) -> None:
	"""Task `on_update`: a visit that may be offered is offered after the save commits."""
	if doc.flags.get("from_offer") or not may_start(doc):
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
	return [
		offer_flow.Offer(row.contractor, row.status, get_datetime(row.reply_by) if row.reply_by else None)
		for row in frappe.get_all(
			OFFER,
			filters={"reference_doctype": TASK, "reference_name": task},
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


def make_offer(visit, rule, contractor: str, number: int) -> None:
	sent = now_datetime()
	offer = frappe.get_doc(
		{
			"doctype": OFFER,
			"reference_doctype": TASK,
			"reference_name": visit.name,
			"contractor": contractor,
			"rule": rule.name,
			"status": offer_flow.OFFERED,
			"offer_number": number,
			"sent_on": sent,
			"reply_by": offer_flow.reply_by(sent, rule),
		}
	).insert(ignore_permissions=True)
	expires = int(time.time() + rule.reply_days * 24 * 60 * 60)
	problem = send_offer(visit, offer, rule, expires)
	if problem:
		offer.db_set({"status": offer_flow.WITHDRAWN, "note": problem})
		needs_person(visit, problem)
		return
	set_assignment(visit.name, OFFERED, None)
	visit.add_comment(
		"Info",
		_("Offered to {0} until {1} ({2}).").format(contractor, format_datetime(offer.reply_by), offer.name),
	)


def send_offer(visit, offer, rule, expires: int) -> str | None:
	"""Emails the offer with its Accept and Decline links. Returns what went wrong when the site cannot send it."""
	address = frappe.db.get_value(SUPPLIER, offer.contractor, "job_email")
	links = offer_link.links(offer.name, expires)
	reply_by = format_datetime(offer.reply_by)
	template = rule.email_template or settings.job_email_template()
	if template:
		email = get_email_template(
			template,
			{**visit.as_dict(), "offer": offer.name, "reply_by": reply_by, **links},
		)
		subject, message = email["subject"], email["message"]
	else:
		subject = _("Job offer: {0}").format(visit.get("subject") or visit.name)
		message = ""
	message += offer_link.links_html(links, reply_by)
	messages_before = len(frappe.local.message_log)
	try:
		frappe.sendmail(
			recipients=[address],
			subject=subject,
			message=message,
			reference_doctype=TASK,
			reference_name=visit.name,
		)
	except frappe.OutgoingEmailError:
		del frappe.local.message_log[messages_before:]
		return _("The offer was not emailed: this site has no outgoing Email Account.")
	return None


def answer(offer_name: str, accepted: bool) -> bool:
	"""Accepts or declines an offer still open. Returns False, and changes nothing, when it is not open any more."""
	status = frappe.db.get_value(OFFER, offer_name, "status", for_update=True)
	if status != offer_flow.OFFERED:
		return False
	offer = frappe.get_doc(OFFER, offer_name)
	offer.db_set(
		{"status": offer_flow.ACCEPTED if accepted else offer_flow.DECLINED, "replied_on": now_datetime()}
	)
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
		comment(task, _("{0} declined the visit ({1}).").format(offer.contractor, offer.name))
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
	"""Withdraws the visit's open offers, so their links say the visit was booked another way."""
	for name in frappe.get_all(
		OFFER,
		filters={"reference_doctype": TASK, "reference_name": task, "status": offer_flow.OFFERED},
		pluck="name",
	):
		frappe.db.set_value(OFFER, name, {"status": offer_flow.WITHDRAWN, "note": note})


def needs_person(visit, note: str) -> None:
	set_assignment(visit.name, NEEDS_PERSON, note)
	comment(visit.name, _("Needs a person: {0}").format(note))


def set_assignment(task: str, status: str, note: str | None) -> None:
	frappe.db.set_value(TASK, task, {"assignment_status": status, "assignment_note": note})


def comment(task: str, text: str) -> None:
	frappe.get_doc(TASK, task).add_comment("Info", text)
