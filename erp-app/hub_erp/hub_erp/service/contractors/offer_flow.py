# License: MIT
"""The offers of a job, one contractor at a time: what happens next, and what an Accept or Decline link may do.

An offer is Offered until the contractor accepts or declines it, or its reply time passes (Expired), or a person books
the job another way (Withdrawn). While one is Offered the job waits. When the last one was declined or expired, the job
goes to the next contractor of the ranked list that the rule may offer it to and that was not offered it before. After
the rule's most offers, or with no contractor left, or when a reply time passed and the rule says "A person", the job
goes on the Needs a Person list. A Withdrawn offer was not the contractor saying no: it does not count toward the most
offers, and its contractor may be offered the job again. A visit that is opened again goes on with its offers: its
Declined and Expired offers still count toward the most offers and their contractors are not offered it again, so it may
go straight back to the Needs a Person list.

No framework here, so the rules can be tested without a site.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from hub_erp.service.contractors.assignment_rule import Rule, may_offer
from hub_erp.service.contractors.pricing import above_cap
from hub_erp.service.offer_rules.names import A_PERSON

OFFERED = "Offered"
ACCEPTED = "Accepted"
DECLINED = "Declined"
EXPIRED = "Expired"
WITHDRAWN = "Withdrawn"

# What the job does next.
WAIT = "wait"
OFFER = "offer"
NEEDS_PERSON = "needs person"
DONE = "done"

# Why a job needs a person. The caller words them for people.
NO_REPLY = "no reply"
MOST_OFFERS = "most offers"
NO_ONE_LEFT = "no one left"

# Why a contractor says no. The contractor may pick one, and add a note.
DECLINE_REASONS = ("Too far", "Too busy", "No skill", "Price", "Other")

# Why the estimated hours of an open offer may not be changed to some number.
NO_HOURS = "no hours"
ABOVE_CAP = "above the cap"

# What an Accept or Decline link may do.
LINK_OK = "ok"
LINK_INVALID = "invalid"
LINK_USED = "used"
LINK_EXPIRED = "expired"
LINK_CLOSED = "closed"


@dataclass(frozen=True)
class Offer:
	contractor: str
	status: str
	reply_by: datetime | None = None


@dataclass(frozen=True)
class Step:
	action: str
	contractor: str = ""
	reason: str = ""


def reply_by(sent: datetime, rule: Rule) -> datetime:
	return sent + timedelta(days=rule.reply_days)


def overdue(offers: list[Offer], now: datetime) -> list[Offer]:
	"""The offers still waiting for a reply whose reply time has passed."""
	return [offer for offer in offers if offer.status == OFFERED and offer.reply_by and offer.reply_by <= now]


def next_step(rule: Rule, rows: list[dict], offers: list[Offer]) -> Step:
	"""What the job does next. `rows` are the contractors the rule's steps keep, ranked; `offers` are the job's offers,
	oldest first, with any overdue one already Expired. A Withdrawn offer does not count, and its contractor may be offered
	the job again."""
	offers = [offer for offer in offers if offer.status != WITHDRAWN]
	if any(offer.status == ACCEPTED for offer in offers):
		return Step(DONE)
	if any(offer.status == OFFERED for offer in offers):
		return Step(WAIT)
	if offers and offers[-1].status == EXPIRED and rule.after_limit == A_PERSON:
		return Step(NEEDS_PERSON, reason=NO_REPLY)
	if len(offers) >= rule.max_offers:
		return Step(NEEDS_PERSON, reason=MOST_OFFERS)
	offered = {offer.contractor for offer in offers}
	contractor = next(
		(row["supplier"] for row in rows if row["supplier"] not in offered and may_offer(rule, row)), ""
	)
	if not contractor:
		return Step(NEEDS_PERSON, reason=NO_ONE_LEFT)
	return Step(OFFER, contractor=contractor)


def hours_problem(hours: float, estimate: float | None, cap: float, by_person: bool) -> str:
	"""Why an open offer may not estimate `hours`, or blank. `estimate` is the cost of those hours and `cap` the rule's most
	(0: none). A rule's own offer may not pass its rule's cap; one a person booked may, since a person chose that
	contractor."""
	if hours <= 0:
		return NO_HOURS
	if not by_person and above_cap(estimate, cap):
		return ABOVE_CAP
	return ""


def decline_note(reason: str | None, note: str | None) -> str | None:
	"""What a Decline keeps in the offer's note: the reason, then the contractor's own words. None when both are blank."""
	parts = ((reason or "").strip(), (note or "").strip())
	return ": ".join(part for part in parts if part) or None


def link_state(signature_ok: bool, status: str | None, expires: int, now: float) -> str:
	"""What a signed Accept or Decline link may do: only a link whose signature holds, for an offer still Offered, before
	its reply time. A used link, an expired one, and one whose job a person gave to someone else say so and change
	nothing."""
	if not signature_ok or status is None:
		return LINK_INVALID
	if status in (ACCEPTED, DECLINED):
		return LINK_USED
	if status == WITHDRAWN:
		return LINK_CLOSED
	if status == EXPIRED or expires <= now:
		return LINK_EXPIRED
	return LINK_OK
