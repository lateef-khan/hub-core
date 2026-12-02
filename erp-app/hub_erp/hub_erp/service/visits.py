# License: MIT
"""The visit: a technician's trip to a unit is the ERP's Task, so one calendar, one assignment and one timesheet path
serve every kind of field work.

- "Book visit" on a Warranty Claim (`make_task`) opens a visit with the claim's customer, address, unit, territory and text,
  under the Project named in Support Settings (`field_service_project`). A claim can have many visits. A claim
  with no address or territory gives the visit the customer's primary address and territory (`customer_place`).
- "Book visit" on an Issue (`make_task_of_issue`) opens the visit of the Issue's open claim. When the Issue has none, the visit
  opens from the Issue and is marked `make_claim`: saving it makes its claim in the same save (`claim_on_insert`), since a visit
  serves a claim. A visit closed without saving leaves nothing.
- "Task" on a submitted Maintenance Schedule (`make_task_from_schedule`) opens a planned visit for one of its
  pending rows, dated on the row. The ERP's own "Maintenance Visit" buttons stay.
- A Task moves what it serves when its status, completion status or link changes (`on_task_update`), as the ERP's
  Maintenance Visit does when it is submitted:
  - the Warranty Claim: Working, or Completed and Partially Completed, is Work In Progress; Completed and Fully
    Completed is Closed, with the date, the user who closed it and the Task's Work Done, and its Issue is Resolved
    when this was the Issue's last open claim (`claims.resolve_issue_of`); Cancelled changes nothing;
  - the Maintenance Schedule row: Completed takes the Task's Completion Status and the Completed On date; a Task
    that leaves Completed puts the row back to Pending.
- A Completed visit whose Work Done or Completed On is corrected moves no status (`refresh_result`): the row takes
  the new date, and the claim takes the new Work Done when this visit is the one that closed it.
- A Completed visit of a claim or of a schedule row needs its Completion Status (`require_completion_status`).
- A Warranty Claim cannot be made Cancelled while one of its Tasks is open (`refuse_cancel_with_open_task`). Warranty
  Claim is not submittable, so the ERP's own rule for visits, in `on_cancel`, never runs on it.
- A new Timesheet row on a claim's Task is billable unless the claim's visit time is covered (`default_billable`:
  `warranty_gate.labor_covered`), a default a person can change after the first save.
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, today

from hub_erp.service import claims, warranty_gate
from hub_erp.service.settings import field_service_project

ISSUE = "Issue"
TASK = "Task"
WARRANTY_CLAIM = "Warranty Claim"
MAINTENANCE_SCHEDULE = "Maintenance Schedule"
SCHEDULE_ROW = "Maintenance Schedule Detail"

COMPLETED = "Completed"
CANCELLED = "Cancelled"
WORKING = "Working"
PENDING_REVIEW = "Pending Review"
OVERDUE = "Overdue"
PARTIAL = "Partially Completed"
FULL = "Fully Completed"
WORK_IN_PROGRESS = "Work In Progress"
CLOSED = "Closed"
PENDING = "Pending"

WATCHED = (
	"status",
	"completion_status",
	"warranty_claim",
	"maintenance_schedule_detail",
)


def waiting(status: str | None, review_date) -> bool:
	"""Whether a contractor's finished visit waits for the office's review. The ERP's daily job turns a Pending Review
	Task into Overdue once its Review Date has passed and its planned end is behind it, so an Overdue Task that still has a
	Review Date waits too. A Task is given a Review Date only by a contractor's Finish, and loses it when it leaves review
	(`review.drop_review_date`)."""
	return status == PENDING_REVIEW or (status == OVERDUE and bool(review_date))


@frappe.whitelist()
def make_task(source_name: str, target_doc=None):
	"""Opens a visit for a Warranty Claim, like the ERP's "Task" button on an Issue. The Task is not saved until
	the person saves it."""
	claim = frappe.get_doc(WARRANTY_CLAIM, source_name)
	claim.check_permission("read")
	if claim.status == CANCELLED:
		frappe.throw(_("{0} is Cancelled.").format(claim.name))
	return visit_of(claim)


def visit_of(claim):
	"""The unsaved visit of a claim, saved or not. A claim not saved yet is named by its Issue."""
	frappe.has_permission(TASK, "create", throw=True)
	new = claim.is_new()
	address, territory = customer_place(
		claim.get("customer"), claim.get("customer_address"), claim.get("territory")
	)
	task = frappe.new_doc(TASK)
	task.update(
		{
			"subject": _("Service visit {0}").format(claim.get("issue") if new else claim.name),
			"description": claim.get("complaint"),
			"project": field_service_project(),
			"company": claim.get("company"),
			"issue": claim.get("issue"),
			"warranty_claim": None if new else claim.name,
			"make_claim": int(new),
			"customer": claim.get("customer"),
			"service_address": address,
			"serial_no": claim.get("serial_no"),
			"item_code": claim.get("item_code"),
			"territory": territory,
		}
	)
	return task


@frappe.whitelist()
def make_task_of_issue(source_name: str, target_doc=None):
	"""Opens a visit for an Issue: the visit of its open Warranty Claim. With no claim, the visit of the claim the Issue would
	make, which is saved with the visit (`claim_on_insert`). Nothing is saved until the person saves the Task."""
	issue = frappe.get_doc(ISSUE, source_name)
	issue.check_permission("read")
	claim_name = claims.open_claim_of(source_name)
	if claim_name:
		return make_task(claim_name)
	return visit_of(claims.make_warranty_claim(source_name))


def claim_on_insert(doc, method=None) -> None:
	"""The `before_insert` hook of Task: a visit opened from an Issue with no claim gets its claim now, in the same save. The
	Issue's open claim is taken when one was made since the visit opened, so two visits do not make two claims."""
	if not doc.get("make_claim") or doc.get("warranty_claim") or not doc.get("issue"):
		return
	doc.warranty_claim = claims.open_claim_of(doc.issue)
	if not doc.warranty_claim:
		claim = claims.make_warranty_claim(doc.issue)
		claim.insert()
		doc.warranty_claim = claim.name
	doc.make_claim = 0


def customer_place(customer: str | None, address: str | None, territory: str | None) -> tuple:
	"""The visit's address and territory: the ones given, else the customer's primary address and territory. The
	claim made from an Issue has neither, so a visit would start with no place to go to."""
	if customer and not (address and territory):
		primary, home = frappe.db.get_value(
			"Customer", customer, ["customer_primary_address", "territory"]
		) or (None, None)
		return address or primary, territory or home
	return address, territory


@frappe.whitelist()
def make_task_from_schedule(source_name: str, row: str):
	"""Opens a planned visit for one pending row of a submitted Maintenance Schedule. The Task is not saved until
	the person saves it."""
	schedule = frappe.get_doc(MAINTENANCE_SCHEDULE, source_name)
	schedule.check_permission("read")
	frappe.has_permission(TASK, "create", throw=True)
	if schedule.docstatus != 1:
		frappe.throw(_("Submit {0} before you plan its visits.").format(schedule.name))
	detail = next((detail for detail in schedule.schedules if detail.name == row), None)
	if not detail:
		frappe.throw(_("{0} has no row {1}.").format(schedule.name, row))
	if detail.completion_status != PENDING:
		frappe.throw(
			_("Row {0} of {1} is already {2}.").format(detail.idx, schedule.name, detail.completion_status)
		)
	open_task = frappe.db.get_value(
		TASK, {"maintenance_schedule_detail": row, "status": ["not in", [COMPLETED, CANCELLED]]}
	)
	if open_task:
		frappe.throw(
			_("Row {0} of {1} already has the open Task {2}.").format(detail.idx, schedule.name, open_task)
		)
	serials = [serial for serial in (detail.serial_no or "").split("\n") if serial.strip()]
	task = frappe.new_doc(TASK)
	task.update(
		{
			"subject": _("Planned visit: {0}").format(detail.item_name or detail.item_code),
			"project": field_service_project(),
			"company": schedule.company,
			"maintenance_schedule_detail": detail.name,
			"customer": schedule.customer,
			"service_address": schedule.customer_address,
			"serial_no": serials[0].strip() if len(serials) == 1 else None,
			"item_code": detail.item_code,
			"territory": schedule.territory,
			"exp_start_date": detail.scheduled_date,
		}
	)
	return task


def on_task_update(doc, method=None) -> None:
	"""The `on_update` hook of Task: moves the Warranty Claim and the Maintenance Schedule row it serves."""
	before = doc.get_doc_before_save()
	if before and all(before.get(field) == doc.get(field) for field in WATCHED):
		if doc.status == COMPLETED:
			refresh_result(doc, before)
		return
	if doc.warranty_claim:
		update_claim(doc)
	if doc.maintenance_schedule_detail:
		update_schedule_row(doc)


def refresh_result(task, before) -> None:
	"""A correction of a Completed visit's Completed On or Work Done reaches what the visit wrote. Only the visit
	that closed the claim, its latest Fully Completed one, writes its Work Done there, so an older visit never
	overwrites it."""
	if task.maintenance_schedule_detail and getdate(task.completed_on) != getdate(before.get("completed_on")):
		frappe.db.set_value(
			SCHEDULE_ROW, task.maintenance_schedule_detail, "actual_date", task.completed_on or today()
		)
	if (
		task.warranty_claim
		and task.completion_status == FULL
		and task.work_done != before.get("work_done")
		and frappe.db.get_value(WARRANTY_CLAIM, task.warranty_claim, "status") == CLOSED
		and closing_task(task.warranty_claim) == task.name
	):
		frappe.db.set_value(WARRANTY_CLAIM, task.warranty_claim, "resolution_details", task.work_done)


def closing_task(claim: str) -> str | None:
	"""The claim's latest Fully Completed visit."""
	latest = frappe.get_all(
		TASK,
		filters={"warranty_claim": claim, "status": COMPLETED, "completion_status": FULL},
		order_by="completed_on desc, creation desc",
		limit=1,
		pluck="name",
	)
	return latest[0] if latest else None


def finished_last(claim: str) -> str | None:
	"""The claim's Completed visit that finished last (the latest Completed On, then the latest made), whatever way it ended."""
	latest = frappe.get_all(
		TASK,
		filters={"warranty_claim": claim, "status": COMPLETED},
		order_by="completed_on desc, creation desc",
		limit=1,
		pluck="name",
	)
	return latest[0] if latest else None


def update_claim(task) -> None:
	"""Working, or Partially Completed: the claim is Work In Progress. Pending Review (a contractor's job waiting for the office)
	moves nothing, except that it reopens a claim this visit's approval closed (Undo approval). Fully Completed: it is Closed, with
	the resolution of its visit. A Completed visit that did not finish last leaves the claim as the last one set it. Written
	straight to the claim, as the ERP's visit does, since the person who completes a visit may not edit claims."""
	values = claim_values(task)
	if not values:
		return

	status = frappe.db.get_value(WARRANTY_CLAIM, task.warranty_claim, "status")
	if status == CANCELLED or not follows_visit(task, status):
		return

	if status == CLOSED and values["status"] == WORK_IN_PROGRESS:
		values.update(resolution_date=None, resolved_by=None, resolution_details=None)

	frappe.db.set_value(WARRANTY_CLAIM, task.warranty_claim, values)
	if values["status"] == CLOSED and status != CLOSED:
		claims.resolve_issue_of(task.warranty_claim)


def claim_values(task) -> dict | None:
	"""What the visit writes on its claim: Closed with the visit's resolution when it is Fully Completed, Work In Progress
	when it is Working, Pending Review or Partially Completed, and nothing for any other status."""
	if task.status == COMPLETED and task.completion_status == FULL:
		return {
			"status": CLOSED,
			"resolution_date": now_datetime(),
			"resolved_by": task.completed_by or frappe.session.user,
			"resolution_details": task.work_done,
		}

	if task.status in (WORKING, PENDING_REVIEW) or (
		task.status == COMPLETED and task.completion_status == PARTIAL
	):
		return {"status": WORK_IN_PROGRESS}

	return None


def follows_visit(task, status: str) -> bool:
	"""Whether the claim, at `status`, takes what this visit says."""
	# A contractor's finished visit waits for review and moves nothing, unless the office undid the approval that closed the
	# claim: then the claim is open again. A claim a later Fully Completed visit closed stays Closed.
	if task.status == PENDING_REVIEW and (status != CLOSED or not closed_the_claim(task)):
		return False

	# The claim follows the visit that finished last, not the one approved last: a visit that finished earlier but was
	# approved later (a contractor's, after the office's review) does not write over it.
	if task.status == COMPLETED:
		last = finished_last(task.warranty_claim)
		if last and last != task.name:
			return False

	return True


def closed_the_claim(task) -> bool:
	"""Whether the visit, before this save, was its claim's closing one (`closing_task`): Fully Completed, and no other Fully
	Completed visit of the claim finished after it."""
	before = task.get_doc_before_save()
	if not before or before.status != COMPLETED or before.completion_status != FULL:
		return False

	other = closing_task(task.warranty_claim)
	if not other:
		return True

	completed_on, creation = frappe.db.get_value(TASK, other, ["completed_on", "creation"])
	return (getdate(before.completed_on), task.creation) > (getdate(completed_on), creation)


def update_schedule_row(task) -> None:
	"""A Completed visit marks its row as the ERP's Maintenance Visit does; a visit that leaves Completed puts
	it back."""
	if task.status == COMPLETED:
		values = {"completion_status": task.completion_status, "actual_date": task.completed_on or today()}
	else:
		before = task.get_doc_before_save()
		if not before or before.status != COMPLETED:
			return
		values = {"completion_status": PENDING, "actual_date": None}
	frappe.db.set_value(SCHEDULE_ROW, task.maintenance_schedule_detail, values)


def require_completion_status(doc, method=None) -> None:
	"""The `validate` hook of Task: a Completed visit of a claim or of a schedule row says how it ended. The
	field is also mandatory in the form; the framework's server does not read that rule."""
	if (
		doc.status == COMPLETED
		and (doc.warranty_claim or doc.maintenance_schedule_detail)
		and not doc.completion_status
	):
		frappe.throw(_("Completion Status is needed to complete a visit."), frappe.MandatoryError)


def refuse_cancel_with_open_task(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: it runs when the claim moves to Cancelled."""
	before = doc.get_doc_before_save()
	if doc.status != CANCELLED or not before or before.status == CANCELLED:
		return
	open_tasks = frappe.get_all(
		TASK, filters={"warranty_claim": doc.name, "status": ["not in", [COMPLETED, CANCELLED]]}, pluck="name"
	)
	if open_tasks:
		frappe.throw(
			_("Complete or cancel the Task {0} before cancelling this Warranty Claim.").format(
				", ".join(open_tasks)
			)
		)


def default_billable(doc, method=None) -> None:
	"""The `before_validate` hook of Timesheet: a new time row on a claim's Task is billable unless the claim's visit
	time is covered (`warranty_gate.labor_covered`). It runs once, when the row is new, so the person's choice after
	that stays."""
	covered = {}
	for row in doc.get("time_logs"):
		if not row.task or not row.is_new():
			continue
		if row.task not in covered:
			claim = frappe.db.get_value(TASK, row.task, "warranty_claim")
			covered[row.task] = warranty_gate.labor_covered(claim) if claim else None
		if covered[row.task] is not None:
			row.is_billable = int(not covered[row.task])


def check_part_visits(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: a part row's visit must be a Task of this claim."""
	for row in doc.get("parts"):
		if row.task and frappe.db.get_value(TASK, row.task, "warranty_claim") != doc.name:
			frappe.throw(
				_("Row {0}: Task {1} is not a visit of this Warranty Claim.").format(row.idx, row.task)
			)


def claim_dashboard(data):
	"""The `override_doctype_dashboards` hook of Warranty Claim: its Connections list its visits, and the quotations, orders
	and invoices that bill it."""
	data.setdefault("transactions", []).append({"label": _("Service"), "items": [TASK]})
	data["transactions"].append(
		{"label": _("Billing"), "items": ["Quotation", "Sales Order", "Sales Invoice"]}
	)
	data.setdefault("non_standard_fieldnames", {}).update(
		{
			TASK: "warranty_claim",
			"Quotation": "warranty_claim",
			"Sales Order": "warranty_claim",
			"Sales Invoice": "warranty_claim",
		}
	)
	return data
