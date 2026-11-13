# License: MIT
"""Who owns a Field Service job, and the readers of one, in one place. Every kind of person who works a job on the
Field Service page asks the same questions: is this job mine, was it taken away from me, may I still change it. The
contractor's calls (`contractors/portal.py`) use it now; it names no role, so a person of another kind can use it too.

A job is a visit: a Task that serves a Warranty Claim or a Maintenance Schedule row (`visits.py`). The readers here read
with the permission check skipped, for a person who has no right on the Task, the Customer, the Address or the claim.
So the caller must first have proved the job is theirs (`job_owner`, `open_job`).

- `job_owner`: who has the job, and whether it was taken away. A job that is not a visit, that does not exist, or that is
  another person's gives the same refusal (`refuse`), so the call tells nothing about it.
- `open_job`: the Task, when it is the caller's and not finished or waiting for review.
- `taken_away`: the jobs the office took from a contractor of the caller.
- `matching`, `names_of`, `customer_of`, `address_of`, `parts_of`: what the job screens read.
"""

from dataclasses import replace

import frappe
from frappe import _

from hub_erp.search import engine
from hub_erp.search.rules import rule_of
from hub_erp.service import visits
from hub_erp.service.contractors import offer_flow

TASK = "Task"
SUPPLIER = "Supplier"
CUSTOMER = "Customer"
CONTACT = "Contact"

DONE = (visits.COMPLETED, visits.CANCELLED)
IS_A_VISIT = [
	[TASK, "warranty_claim", "is", "set"],
	[TASK, "maintenance_schedule_detail", "is", "set"],
]

TAKEN_AWAY = """
	select offer.reference_name, offer.party
	from `tabAssignment Offer` offer
	join `tabTask` job on job.name = offer.reference_name
	where offer.reference_doctype = %(task_doctype)s
		and offer.party_type = %(supplier)s
		and offer.status = %(accepted)s
		and offer.party in %(companies)s
		and (job.contractor is null or job.contractor not in %(companies)s)
		and (%(task)s is null or offer.reference_name = %(task)s)
"""


def refuse() -> None:
	frappe.throw(_("This job is not yours."), frappe.PermissionError)


def is_visit(task) -> bool:
	"""Whether the Task (a document or a row with these fields) serves a Warranty Claim or a Maintenance Schedule row."""
	return bool(task.warranty_claim or task.maintenance_schedule_detail)


def taken_away(companies: list[str], task: str | None = None) -> dict[str, str]:
	"""The jobs the office took from a contractor of the caller, each with the contractor that had it. `task` narrows it
	to one job. One query, by the offers' supplier."""
	rows = frappe.db.sql(
		TAKEN_AWAY,
		{
			"task_doctype": TASK,
			"supplier": SUPPLIER,
			"accepted": offer_flow.ACCEPTED,
			"companies": tuple(companies),
			"task": task,
		},
	)

	return {name: contractor for name, contractor in rows}


def job_owner(task: str, companies: list[str]) -> tuple[str, bool]:
	"""The contractor that has the job, and whether the job was taken away from it. A job that is not a visit, that
	does not exist, or that is another company's gives the same refusal, so the call tells nothing about it."""
	row = frappe.db.get_value(
		TASK, task, ["contractor", "warranty_claim", "maintenance_schedule_detail"], as_dict=True
	)
	if row and is_visit(row):
		if row.contractor in companies:
			return row.contractor, False

		gone = taken_away(companies, task)
		if task in gone:
			return gone[task], True

	refuse()


def open_job(task: str, companies: list[str]):
	"""The Task, when it is one of the caller's contractors' and not finished."""
	lost = job_owner(task, companies)[1]
	if lost:
		refuse()

	doc = frappe.get_doc(TASK, task)
	if doc.status in DONE:
		frappe.throw(_("{0} is already finished.").format(task), frappe.ValidationError)
	if visits.waiting(doc.status, doc.review_date):
		frappe.throw(_("{0} is waiting for the office to review it.").format(task), frappe.ValidationError)

	return doc


def matching(names: list[str], search: str | None, by_customer: bool = True) -> list[str]:
	"""The jobs of `names` that the Task search rule finds by `search` (`phone_visit.matching`). Without `by_customer`, a job is
	not found by its customer, nor by a word, which may be the customer's name. All of `names` when there is no search.

	A contractor user cannot read Task, Customer or Global Search in Desk: `names` are already the contractor's own jobs, so the
	search reads past the caller's rights, as the rest of the portal does (`check_contractor`)."""
	text = (search or "").strip()
	if not text or not names:
		return names

	rule = rule_of(TASK)
	if not by_customer:
		rule = replace(
			rule,
			fields_prefix=tuple(field for field in rule.fields_prefix if field != "customer"),
			words=False,
			linked=(),
		)
	rows = engine.find(
		TASK, text, [[TASK, "name", "in", names]], page_len=len(names), rule=rule, ignore_permissions=True
	)

	return [row["name"] for row in rows]


def names_of(doctype: str, field: str, names: set) -> dict:
	names = {name for name in names if name}
	if not names:
		return {}

	return dict(
		frappe.get_all(doctype, filters={"name": ("in", list(names))}, fields=["name", field], as_list=True)
	)


def customer_of(customer: str) -> dict:
	"""The customer's name and phone, the phone of the primary Contact when the Customer has none."""
	values = frappe.db.get_value(
		CUSTOMER, customer, ["customer_name", "mobile_no", "customer_primary_contact"], as_dict=True
	)
	if not values:
		return {}

	phone = values.mobile_no
	if not phone and values.customer_primary_contact:
		person = frappe.db.get_value(
			CONTACT, values.customer_primary_contact, ["mobile_no", "phone"], as_dict=True
		)
		phone = person and (person.mobile_no or person.phone)

	return {"customer_name": values.customer_name, "phone": phone}


def primary_address(customer: str | None) -> str | None:
	"""The Customer's primary Address, where a visit with no Service Address takes place."""
	return frappe.db.get_value(CUSTOMER, customer, "customer_primary_address") if customer else None


def address_of(doc) -> str | None:
	"""The visit's Service Address, else the Customer's primary address."""
	return doc.service_address or primary_address(doc.customer) or None


def parts_of(doc, claim) -> list:
	"""The claim's Parts rows this job may show: a row names the visit that used it, and one with no visit belongs to every
	visit of the claim. Each kind of person reads the columns it needs."""
	if not claim:
		return []

	return [row for row in claim.get("parts") if row.task in (None, "", doc.name)]
