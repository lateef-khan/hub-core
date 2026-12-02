# License: MIT
"""The office's review of a contractor's finished job (a "Result review").

A contractor's Finish (`portal.finish_visit`) leaves the Task in the ERP's own status Pending Review, due for review on its
Review Date. The office reviews it on the Task, with three buttons (`public/js/task.js`). Each call needs the right to write the
Task, which the ERP gives the role Projects User; a company narrows that in Role Permissions.

- `approve_result`: the Task is Completed, with the contractor's result and finish day. The office may correct the hours first.
  For the hourly pay types the Purchase Order's Labor Hour line then holds the real hours (`purchase_order.change_labor_hours`).
- `send_back_result`: a note is needed. The Task goes back to Working with the note (the Task's Review Note, which Field Service
  shows and the Notification "Result sent back" sends), and the contractor finishes it again. There is no limit on rounds.
- `undo_approval`: a Completed contractor job goes back to Pending Review, until a Purchase Invoice exists for its order.

A Pending Review Task that the ERP's daily job turned Overdue (`visits.waiting`) is reviewed the same way. A job that leaves
review some other way, such as a status the office sets by hand on the Task form, loses its Review Date (`drop_review_date`). A staff technician's
visit has no review: `phone_visit.complete_visit` completes it.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from hub_erp.service import visits
from hub_erp.service.contractors import finish_rules, offer_flow, pricing, purchase_order

TASK = "Task"
SUPPLIER = "Supplier"
OFFER = "Assignment Offer"


def waiting_job(task: str):
	"""The Task, when the caller may write it and it is a contractor's finished job that waits for review."""
	doc = frappe.get_doc(TASK, task)
	doc.check_permission("write")

	if not doc.contractor or not visits.waiting(doc.status, doc.review_date):
		frappe.throw(_("{0} is not waiting for review.").format(task), frappe.ValidationError)

	return doc


def drop_review_date(doc, method=None) -> None:
	"""The `validate` hook of Task: a contractor's job that is not Pending Review or Overdue loses its Review Date. The ERP
	turns an open Task Overdue without a save, so a date left on a job the office moved to Working by hand would later make
	it look like a result that waits for review (`visits.waiting`)."""
	if doc.get("contractor") and doc.status not in (visits.PENDING_REVIEW, visits.OVERDUE):
		doc.review_date = None


def order_of(task: str, contractor: str) -> str | None:
	"""The Purchase Order made when `contractor` accepted the job, or None."""
	orders = frappe.get_all(
		OFFER,
		filters={
			"reference_doctype": TASK,
			"reference_name": task,
			"party_type": "Supplier",
			"party": contractor,
			"status": offer_flow.ACCEPTED,
			"purchase_order": ("is", "set"),
		},
		fields=["purchase_order"],
		order_by="creation desc",
		limit=1,
	)

	return orders[0]["purchase_order"] if orders else None


def real_hours(doc, corrected: float | str | None, hourly: bool) -> float | None:
	"""The hours the job is approved with: the office's correction, else the contractor's. An hourly job needs them."""
	if corrected not in (None, ""):
		hours = flt(corrected)
		problem = finish_rules.hours_error(hours)
		if problem:
			frappe.throw(problem, frappe.ValidationError)

		return hours

	hours = flt(doc.contractor_hours) or None
	if hourly and hours is None:
		frappe.throw(
			_("Write the hours on site to approve an hourly job: up to {0}, in steps of {1}.").format(
				finish_rules.MAX_HOURS, finish_rules.HOURS_STEP
			),
			frappe.ValidationError,
		)

	return hours


@frappe.whitelist(methods=["POST"])
def approve_result(task: str, hours: float | str | None = None) -> dict:
	"""Completes the job with the contractor's result. `hours`: the office's correction of the hours on site; with none, the
	contractor's. For an hourly pay type they replace the Labor Hour quantity of the job's Purchase Order. Returns the Task's
	new `status`."""
	doc = waiting_job(task)
	pay = frappe.db.get_value(SUPPLIER, doc.contractor, "labor_pricing") or ""
	hourly = pricing.needs_rate(pay)
	worked = real_hours(doc, hours, hourly)
	order = order_of(task, doc.contractor)

	order_kept = False
	if hourly and order:
		order_kept = not purchase_order.change_labor_hours(order, worked)

	if worked is not None:
		doc.contractor_hours = worked
	doc.status = visits.COMPLETED
	doc.completed_by = frappe.session.user
	doc.review_date = None
	doc.save()

	doc.add_comment("Info", _("{0} approved the result.").format(frappe.session.user))

	if order_kept:
		doc.add_comment(
			"Info",
			_("Purchase Order {0} was not changed: it is not submitted or has no Labor Hour line.").format(
				order
			),
		)

	return {"status": doc.status}


@frappe.whitelist(methods=["POST"])
def send_back_result(task: str, note: str) -> dict:
	"""Sends the job back to the contractor: Working again, with `note` (needed) for the contractor to read in Field Service.
	The finish day and the Review Date are cleared; the next Finish sets them. Returns the Task's new `status`."""
	text = (note or "").strip()
	if not text:
		frappe.throw(_("Write a note for the contractor."), frappe.MandatoryError)

	doc = waiting_job(task)
	doc.status = visits.WORKING
	doc.review_note = text
	doc.review_date = None
	doc.completed_on = None
	doc.save()

	doc.add_comment("Info", _("{0} sent the result back: {1}").format(frappe.session.user, text))

	return {"status": doc.status}


@frappe.whitelist(methods=["POST"])
def undo_approval(task: str) -> dict:
	"""Takes back an approval: the Completed contractor job waits for review again, until a Purchase Invoice exists for its
	order. A claim another visit closed stays Closed, and the Task's timeline says so. The finish day stays, and the Review Date is that day plus the review time. Returns the Task's new `status`."""
	doc = frappe.get_doc(TASK, task)
	doc.check_permission("write")

	if doc.status != visits.COMPLETED or not doc.contractor:
		frappe.throw(_("{0} is not an approved contractor job.").format(task), frappe.ValidationError)

	order = order_of(task, doc.contractor)
	if order and purchase_order.is_billed(order):
		frappe.throw(
			_("A Purchase Invoice exists for Purchase Order {0}. The approval cannot be undone.").format(
				order
			),
			frappe.ValidationError,
		)

	finished_on = getdate(doc.completed_on or today())
	doc.status = visits.PENDING_REVIEW
	doc.save()
	# The ERP clears Completed On when a Completed Task is reopened, so the finish day is written back after the save.
	doc.db_set({"completed_on": finished_on, "review_date": finish_rules.review_due(finished_on)})

	doc.add_comment("Info", _("{0} undid the approval.").format(frappe.session.user))

	# The save's hooks reopen the claim only when this visit closed it (`visits.update_claim`).
	if (
		doc.warranty_claim
		and frappe.db.get_value("Warranty Claim", doc.warranty_claim, "status") == visits.CLOSED
	):
		doc.add_comment(
			"Info",
			_("Warranty Claim {0} was left Closed: another visit closed it.").format(doc.warranty_claim),
		)

	return {"status": doc.status}
