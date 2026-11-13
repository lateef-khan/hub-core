# License: MIT
"""The offers of a contractor user in Field Service: the Offers tab, and the answer.

As in `portal.py`, each call first checks the person's contractors (`contractor_user.check_contractor`), and an offer is
the caller's only when it is one of their contractors'. Another company's offer and an offer that is not there give the same
refusal, so the call tells nothing about it. A contractor user has no right on an Assignment Offer or a Task (and gets none), so
the calls read with the permission check skipped, and answer through `offers.answer`, the path a link and the office's
buttons take.

- `my_offers`: the open offers of the person's contractors (Offered, before their reply time), the soonest reply first. An
  answered, expired or withdrawn offer is not in the list. Each has the job as the signed-link page shows it before an Accept,
  with no customer name, phone or address: the title, the model, the postal code, the problem and the day, and the pay
  estimate of the contractor (`explorer.priced`: its labor pricing on its Price List, for the hours the offer estimates).
  It is the amount of the Purchase Order that the Accept makes (`purchase_order.py`).
- `answer_offer`: Accept, or Decline with an optional reason (`offer_flow.DECLINE_REASONS`) and note, kept in the offer's note.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, getdate, now_datetime

from hub_erp.service import field_jobs
from hub_erp.service.contractors import explorer, offer_flow, offers, portal, settings
from hub_erp.service.contractors.contractor_user import check_contractor

OFFER = "Assignment Offer"
TASK = "Task"
SUPPLIER = "Supplier"
ITEM = "Item"
ADDRESS = "Address"
CLAIM = "Warranty Claim"

JOB_FIELDS = [
	"name",
	"subject",
	"item_code",
	"service_address",
	"warranty_claim",
	"description",
	"exp_start_date",
	"exp_end_date",
]


def refuse() -> None:
	frappe.throw(_("This offer is not yours."), frappe.PermissionError)


@frappe.whitelist()
def my_offers(company: str | None = None) -> list[dict]:
	"""The open offers of the caller's contractors, or of the one `company`, the soonest reply first."""
	companies = portal.chosen(check_contractor(), company)
	rows = frappe.get_all(
		OFFER,
		filters={
			"party_type": SUPPLIER,
			"party": ("in", companies),
			"status": offer_flow.OFFERED,
			"reference_doctype": TASK,
			"reply_by": (">", now_datetime()),
		},
		fields=["name", "party", "reference_name", "reply_by", "estimate_hours"],
		order_by="reply_by asc, creation asc",
	)
	if not rows:
		return []

	jobs = jobs_of({row.reference_name for row in rows})
	pay = estimates(companies, rows)

	return [
		offer_of(row, jobs[row.reference_name], pay.get(row.name, {}))
		for row in rows
		if row.reference_name in jobs
	]


def jobs_of(names: set[str]) -> dict:
	"""Each job of `names` with the facts an offer shows: the model's name, the postal code and the problem."""
	rows = frappe.get_all(TASK, filters={"name": ("in", list(names))}, fields=JOB_FIELDS)
	items = field_jobs.names_of(ITEM, "item_name", {row.item_code for row in rows})
	postal_codes = field_jobs.names_of(ADDRESS, "pincode", {row.service_address for row in rows})
	claims = {
		claim.name: claim
		for claim in frappe.get_all(
			CLAIM,
			filters={"name": ("in", [row.warranty_claim for row in rows if row.warranty_claim])},
			fields=["name", "complaint"],
		)
	}

	return {
		row.name: {
			"row": row,
			"item_name": items.get(row.item_code) or row.item_code,
			"postal_code": postal_codes.get(row.service_address) or "",
			"problem": portal.problem_of(row, claims.get(row.warranty_claim)),
		}
		for row in rows
	}


def estimates(companies: list[str], rows: list) -> dict[str, dict]:
	"""What each offer pays its contractor for the job by the contractor's labor pricing: the amount as money, and how it
	adds up, for the hours the offer estimates (those of Support Settings for an offer from before it kept them). Blank when
	the pricing is not set or a price it needs is missing."""
	suppliers = {
		supplier.name: supplier
		for supplier in frappe.get_all(
			SUPPLIER,
			filters={"name": ("in", companies)},
			fields=["name", "labor_pricing", "default_price_list"],
		)
	}
	prices = explorer.read_prices(list(suppliers.values()))
	found = {}
	for row in rows:
		supplier = suppliers.get(row.party)
		if not supplier:
			continue

		priced = explorer.priced(
			supplier, prices.get(supplier.name, {}), flt(row.estimate_hours) or settings.estimate_hours()
		)
		amount = priced["estimate"]
		found[row.name] = {
			"estimate": fmt_money(amount, currency=priced["currency"]) if amount is not None else None,
			"estimate_basis": priced["estimate_basis"] if amount is not None else "",
		}

	return found


def visit_by(row) -> str | None:
	"""The day the office wants the visit by: the job's planned end, else its planned start. None when it has neither."""
	planned = row.exp_end_date or row.exp_start_date

	return str(getdate(planned)) if planned else None


def offer_of(row, job: dict, pay: dict) -> dict:
	task = job["row"]

	return {
		"name": row.name,
		"company": row.party,
		"task": task.name,
		"subject": task.subject,
		"item_name": job["item_name"],
		"postal_code": job["postal_code"],
		"problem": job["problem"],
		"exp_start_date": task.exp_start_date,
		"exp_end_date": task.exp_end_date,
		"visit_by": visit_by(task),
		"reply_by": row.reply_by,
		"estimate": pay.get("estimate"),
		"estimate_basis": pay.get("estimate_basis") or "",
	}


@frappe.whitelist(methods=["POST"])
def answer_offer(offer: str, accepted: int | str, reason: str | None = None, note: str | None = None) -> str:
	"""Accepts or declines an open offer of one of the caller's contractors. A Decline may give one of
	`offer_flow.DECLINE_REASONS` and a note; they are kept in the offer's note and on the job's timeline. Refuses an offer
	that is answered, closed or past its reply time, as a link does. Returns the offer's new status."""
	companies = check_contractor()
	values = frappe.db.get_value(
		OFFER,
		offer,
		["party_type", "party", "status", "link_expires", "reference_doctype", "reference_name"],
		as_dict=True,
	)
	if (
		not values
		or values.party_type != SUPPLIER
		or values.party not in companies
		or values.reference_doctype != TASK
	):
		refuse()

	accepting = bool(cint(accepted))
	if reason and reason not in offer_flow.DECLINE_REASONS:
		frappe.throw(_("Pick one of the reasons."), frappe.ValidationError)

	kept = None if accepting else offer_flow.decline_note(reason, note)

	return offers.answer_checked(offer, values, accepting, kept)
