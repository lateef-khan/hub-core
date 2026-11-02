# License: MIT
"""The calls behind Field Service for a contractor user (`contractor_user.py`). The page uses these in place of
`phone_visit`'s when the person is one (`field_service.page_boot`), under the same names, so one screen serves both.

A contractor user has no right on a Task, a Warranty Claim, an Address or a Contact, and must not get one. So every call
here first checks the person's contractors (`contractor_user.check_contractor`) and that the job is one of theirs, and
then reads and writes with the permission check skipped. The change is still saved as the person's own user, so the
Task's history names them.

- `my_visits`, `done_visits`: the jobs of the person's contractors, one list for all of them (each card names its
  contractor, `company`), as `phone_visit`'s are. `company` narrows it to one.
- `get_visit`: one job.
- `finish_visit`: the job is Completed with how it ended, what was done, the hours on site, the parts put in, and the
  customer's signature; the Task's hooks (`visits.on_task_update`) then close the claim and its Issue. Once finished, a
  job is locked.
- `upload_photo`, `delete_photo`: photos of the job, private Files of the kind "Photo".

Customer name, phone and address are shown while the job is the contractor's to do. They are left out once the job is
finished or cancelled, and a job the office took away from the contractor shows only as Cancelled, with its number. A
job is taken away when the Task's history (its Version rows, Track Changes) shows its Contractor changed from the
contractor, and its Contractor is now another or none, however the contractor got it (an accepted offer or Book visit).
Until a review step exists, a finished job counts as approved.
"""

import json

import frappe
from frappe import _
from frappe.query_builder import Criterion, CustomFunction
from frappe.utils import cint, flt, strip_html_tags

from hub_erp.service import phone_visit, visits
from hub_erp.service.contractors import finish_rules
from hub_erp.service.contractors.contractor_user import check_contractor
from hub_erp.service.customer_summary import address_line
from hub_erp.shared.company_hooks import hook_flag

TASK = "Task"
CLAIM = "Warranty Claim"
CLAIM_PART = "Warranty Claim Part"
CUSTOMER = "Customer"
CONTACT = "Contact"
ITEM = "Item"
FILE = "File"
FILE_DOCUMENT_TYPE = "File Document Type"
VERSION = "Version"
CONTRACTOR = "contractor"
JsonContains = CustomFunction("JSON_CONTAINS", ["target", "candidate", "path"])
JsonPair = CustomFunction("JSON_ARRAY", ["first", "second"])
JsonList = CustomFunction("JSON_ARRAY", ["only"])

PHOTO_KIND = "Photo"
# The company app sets this to True when it pays a flat rate: Finish then has no hours field.
HIDE_HOURS = "hub_erp_hide_contractor_hours"

LIST_FIELDS = [*phone_visit.LIST_FIELDS, "contractor", "completed_on"]


def show_hours() -> bool:
	return not hook_flag(HIDE_HOURS)


def refuse() -> None:
	frappe.throw(_("This job is not yours."), frappe.PermissionError)


def chosen(companies: list[str], company: str | None) -> list[str]:
	"""All of the caller's contractors, or the one asked for."""
	if not company:
		return companies
	if company not in companies:
		refuse()

	return [company]


def taken_away(companies: list[str], task: str | None = None) -> dict[str, str]:
	"""The jobs the office took from a contractor of the caller, each with the contractor that had it. `task` narrows it
	to one job."""
	had = {}
	for name, data in contractor_changes(companies, task):
		for field, old, _new in json.loads(data or "{}").get("changed") or []:
			if field == CONTRACTOR and old in companies:
				had[name] = old

	return had


def contractor_changes(companies: list[str], task: str | None = None) -> list[tuple[str, str]]:
	"""`(task, data)` of the Version rows, oldest first, whose changes have a Contractor row naming one of `companies`,
	of the visits whose Contractor is now another or none: the history of the jobs those companies were given and lost.
	One query; the names are query parameters."""
	version, job = frappe.qb.DocType(VERSION), frappe.qb.DocType(TASK)
	query = (
		frappe.qb.from_(version)
		.join(job)
		.on(job.name == version.docname)
		.select(version.docname, version.data)
		.where(version.ref_doctype == TASK)
		.where(job.contractor.isnull() | job.contractor.notin(companies))
		.where((job.warranty_claim != "") | (job.maintenance_schedule_detail != ""))
		.where(
			Criterion.any(
				[
					JsonContains(version.data, JsonList(JsonPair(CONTRACTOR, name)), "$.changed") == 1
					for name in companies
				]
			)
		)
		.orderby(version.creation)
	)
	if task:
		query = query.where(version.docname == task)

	return query.run()


def job_owner(task: str, companies: list[str]) -> tuple[str, bool]:
	"""The contractor that has the job, and whether the job was taken away from it. A job that is not a visit, that
	does not exist, or that is another company's gives the same refusal, so the call tells nothing about it."""
	row = frappe.db.get_value(
		TASK, task, ["contractor", "warranty_claim", "maintenance_schedule_detail"], as_dict=True
	)
	if row and (row.warranty_claim or row.maintenance_schedule_detail):
		if row.contractor in companies:
			return row.contractor, False

		gone = taken_away(companies, task)
		if task in gone:
			return gone[task], True

	refuse()


def open_job(task: str):
	"""The Task, when it is the caller's contractor's and not finished."""
	lost = job_owner(task, check_contractor())[1]
	if lost:
		refuse()

	doc = frappe.get_doc(TASK, task)
	if doc.status in phone_visit.DONE:
		frappe.throw(_("{0} is already finished.").format(task), frappe.ValidationError)

	return doc


@frappe.whitelist()
def my_visits(search: str | None = None, company: str | None = None) -> dict:
	"""The open jobs of the caller's contractors, grouped by the day they are planned for (`phone_visit.my_visits`)."""
	companies = chosen(check_contractor(), company)
	names = frappe.get_all(
		TASK,
		filters={"contractor": ("in", companies), "status": ("not in", phone_visit.DONE)},
		or_filters=phone_visit.IS_A_VISIT,
		pluck="name",
	)
	rows = rows_of(matching(names, search), "exp_start_date asc, creation asc", limit=100)

	by_group = {key: [] for key, _label in phone_visit.GROUPS}
	for card in cards_of(rows, {}):
		by_group[phone_visit.group_of(card["exp_start_date"])].append(card)

	return {
		"groups": [
			{"key": key, "label": _(label), "visits": by_group[key]}
			for key, label in phone_visit.GROUPS
			if by_group[key]
		]
	}


@frappe.whitelist()
def done_visits(start: int = 0, search: str | None = None, company: str | None = None) -> dict:
	"""The finished and cancelled jobs, and those taken away, the last one completed first, a page at a time."""
	companies = chosen(check_contractor(), company)
	finished = frappe.get_all(
		TASK,
		filters={"contractor": ("in", companies), "status": ("in", phone_visit.DONE)},
		or_filters=phone_visit.IS_A_VISIT,
		pluck="name",
	)

	# A finished job's customer is hidden, so a search may not find it by the customer. A job taken away shows nothing
	# to search, so a search finds none.
	searching = bool((search or "").strip())
	gone = taken_away(companies)
	names = matching(finished, search, by_customer=False) + ([] if searching else list(gone))

	rows = rows_of(
		names,
		"completed_on desc, name desc",
		limit_start=max(cint(start), 0),
		limit_page_length=phone_visit.PAGE_SIZE + 1,
	)

	return {
		"visits": cards_of(rows[: phone_visit.PAGE_SIZE], gone),
		"has_more": len(rows) > phone_visit.PAGE_SIZE,
	}


def rows_of(names: list[str], order_by: str, **page) -> list:
	if not names:
		return []

	return frappe.get_all(
		TASK, filters={"name": ("in", names)}, fields=LIST_FIELDS, order_by=order_by, **page
	)


def matching(names: list[str], search: str | None, by_customer: bool = True) -> list[str]:
	"""The jobs of `names` whose serial no or warranty claim contains `search`, and, with `by_customer`, whose customer
	(its name too) does. All of `names` when there is no search."""
	text = (search or "").strip()
	if not text or not names:
		return names

	like = f"%{text}%"
	or_filters = [[TASK, "serial_no", "like", like], [TASK, "warranty_claim", "like", like]]
	if by_customer:
		or_filters.append([TASK, "customer", "like", like])
		customers = frappe.get_all(
			CUSTOMER,
			filters={"customer_name": ("like", like)},
			pluck="name",
			limit=phone_visit.SEARCH_RESULT_LIMIT,
		)
		if customers:
			or_filters.append([TASK, "customer", "in", customers])

	return frappe.get_all(TASK, filters={"name": ("in", names)}, or_filters=or_filters, pluck="name")


def names_of(doctype: str, field: str, names: set) -> dict:
	names = {name for name in names if name}
	if not names:
		return {}

	return dict(
		frappe.get_all(doctype, filters={"name": ("in", list(names))}, fields=["name", field], as_list=True)
	)


def cards_of(rows: list, gone: dict[str, str]) -> list[dict]:
	"""The list rows with the names the contractor reads. A finished or cancelled job has no customer name or address;
	a job taken away has no unit either, and says Cancelled."""
	shown = [row for row in rows if row.name not in gone and row.status not in phone_visit.DONE]
	customers = names_of(CUSTOMER, "customer_name", {row.customer for row in shown})
	items = names_of(ITEM, "item_name", {row.item_code for row in rows})

	cards = []
	for row in rows:
		lost = row.name in gone
		hidden = lost or row.status in phone_visit.DONE
		cards.append(
			{
				"name": row.name,
				"subject": row.subject,
				"status": visits.CANCELLED if lost else row.status,
				"exp_start_date": row.exp_start_date,
				"exp_end_date": row.exp_end_date,
				"company": gone.get(row.name) or row.contractor,
				"serial_no": None if lost else row.serial_no,
				"item_code": row.item_code,
				"item_name": items.get(row.item_code) or row.item_code,
				"completion_status": None if lost else row.completion_status,
				"completed_on": None if lost else row.completed_on,
				"customer_name": None if hidden else customers.get(row.customer) or row.customer,
				"address": None if hidden or not row.service_address else address_line(row.service_address),
			}
		)

	return cards


@frappe.whitelist()
def get_visit(task: str) -> dict:
	"""One job, for the job screen."""
	company, lost = job_owner(task, check_contractor())

	return visit_of(frappe.get_doc(TASK, task), company, lost)


def visit_of(doc, company: str, lost: bool) -> dict:
	done = lost or doc.status in phone_visit.DONE
	hidden = done
	claim = None if lost else claim_of(doc)
	customer = {} if hidden or not doc.customer else customer_of(doc.customer)
	address = None if hidden else place_of(doc)
	item_name = frappe.db.get_value(ITEM, doc.item_code, "item_name") if doc.item_code else None

	return {
		"name": doc.name,
		"subject": doc.subject,
		"status": visits.CANCELLED if lost else doc.status,
		"exp_start_date": doc.exp_start_date,
		"exp_end_date": doc.exp_end_date,
		"company": company,
		"customer_name": customer.get("customer_name"),
		"phone": customer.get("phone"),
		"tel": phone_visit.tel_number(customer.get("phone")),
		"address": address,
		"maps_url": phone_visit.maps_url(address),
		"serial_no": None if lost else doc.serial_no,
		"item_code": doc.item_code,
		"item_name": item_name or doc.item_code,
		"problem": "" if lost else problem_of(doc, claim),
		"parts": [] if lost else parts_of(doc, claim),
		"completion_status": None if lost else doc.completion_status,
		"completion_statuses": list(phone_visit.COMPLETION_STATUSES),
		"work_done": None if lost else doc.work_done,
		"hours": None if lost else doc.get("contractor_hours"),
		"other_parts_used": None if lost else doc.get("other_parts_used"),
		"signed_by": None if lost else doc.signed_by,
		"signed": not lost and bool(doc.customer_signature),
		"customer_not_present": 0 if lost else cint(doc.get("customer_not_present")),
		"not_present_reason": None if lost else doc.get("not_present_reason"),
		"photos": [] if lost else photos_of(doc.name),
		"max_photos": finish_rules.MAX_PHOTOS,
		"show_hours": show_hours(),
		"details_hidden": hidden,
		"is_done": done,
		"can_finish": not done,
	}


def claim_of(doc):
	return frappe.get_doc(CLAIM, doc.warranty_claim) if doc.warranty_claim else None


def problem_of(doc, claim) -> str:
	return strip_html_tags((claim.complaint if claim else None) or doc.description or "").strip()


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


def place_of(doc) -> str | None:
	"""The visit's Service Address on one line, else the Customer's primary address."""
	name = doc.service_address
	if not name and doc.customer:
		name = frappe.db.get_value(CUSTOMER, doc.customer, "customer_primary_address")

	return address_line(name) if name else None


def parts_of(doc, claim) -> list[dict]:
	"""The claim's Parts rows this job may show: a row names the visit that used it, and one with no visit belongs to every
	visit of the claim. Whether a part is covered is the company's billing, so it is left out."""
	if not claim:
		return []

	return [
		{
			"name": row.name,
			"action": row.action,
			"item_code": row.item_code,
			"item_name": row.item_name,
			"qty": flt(row.qty),
			"installed": cint(row.installed),
		}
		for row in claim.get("parts")
		if row.task in (None, "", doc.name)
	]


def photo_filters(task: str) -> dict:
	return {"attached_to_doctype": TASK, "attached_to_name": task, "document_type": PHOTO_KIND}


def photos_of(task: str) -> list[dict]:
	"""The job's photos by name. A private file cannot be shown to a contractor user, so the list has no picture. `own`:
	the caller added it, and may delete it until the job is finished."""
	return [
		{"name": row.name, "file_name": row.file_name, "own": row.owner == frappe.session.user}
		for row in frappe.get_all(
			FILE, filters=photo_filters(task), fields=["name", "file_name", "owner"], order_by="creation asc"
		)
	]


@frappe.whitelist(methods=["POST"])
def finish_visit(
	task: str,
	completion_status: str,
	work_done: str | None = None,
	hours: float | str | None = None,
	parts_installed: list | str | None = None,
	other_parts_used: str | None = None,
	signed_by: str | None = None,
	signature: str | None = None,
	customer_not_present: int | str = 0,
	not_present_reason: str | None = None,
) -> dict:
	"""Completes the job as `phone_visit.complete_visit` does, from the Finish form: how it ended, what was done, the hours on
	site (when the company asks for them), the parts of the claim that were put in, the other parts used, and the
	customer's signature, or why the customer was not there. Returns the job as `get_visit` does."""
	doc = open_job(task)

	if completion_status not in phone_visit.COMPLETION_STATUSES:
		frappe.throw(
			_("Say how the job ended: {0}.").format(
				" / ".join(_(s) for s in phone_visit.COMPLETION_STATUSES)
			),
			frappe.MandatoryError,
		)

	work = clean(work_done)
	if not work:
		frappe.throw(_("Write what was done."), frappe.MandatoryError)

	if show_hours():
		refuse_with(finish_rules.hours_error(flt(hours) if hours not in (None, "") else None))

	absent = bool(cint(customer_not_present))
	refuse_with(
		finish_rules.signature_error(
			absent, clean(not_present_reason) or "", clean(signed_by) or "", signature or ""
		)
	)
	ticked = ticked_parts(doc, parts_installed)

	values = {
		"status": visits.COMPLETED,
		"completion_status": completion_status,
		"work_done": work,
		"other_parts_used": clean(other_parts_used),
		"customer_not_present": int(absent),
		"not_present_reason": clean(not_present_reason) if absent else None,
		"signed_by": None if absent else clean(signed_by),
		"customer_signature": None if absent else phone_visit.checked_signature(signature),
	}
	if show_hours():
		values["contractor_hours"] = flt(hours)

	doc.update(values)
	doc.save(ignore_permissions=True)
	mark_installed(doc, ticked)

	return get_visit(task)


def clean(text: str | None) -> str | None:
	return (text or "").strip() or None


def refuse_with(problem: str | None) -> None:
	if problem:
		frappe.throw(problem, frappe.ValidationError)


def ticked_parts(doc, parts_installed: list | str | None) -> set[str]:
	"""The claim's Parts rows the contractor ticked as installed. Each must be a row this job shows."""
	ticked = set(frappe.parse_json(parts_installed) if parts_installed else [])
	if ticked - {part["name"] for part in parts_of(doc, claim_of(doc))}:
		frappe.throw(_("A part is not on this job."), frappe.ValidationError)

	return ticked


def mark_installed(doc, ticked: set[str]) -> None:
	"""Writes the Installed tick straight to the claim's rows, as the Task's hooks write the claim: the contractor may not
	edit a claim, and a part row's other fields are the company's billing."""
	for part in parts_of(doc, claim_of(doc)):
		frappe.db.set_value(
			CLAIM_PART, part["name"], "installed", int(part["name"] in ticked), update_modified=False
		)


@frappe.whitelist(methods=["POST"])
def upload_photo(task: str) -> dict:
	"""Adds the posted picture (the form field `file`) to the job as a private File of the kind Photo. Returns the job's
	photos."""
	doc = open_job(task)
	upload = frappe.request.files.get("file")
	if not upload:
		frappe.throw(_("Choose a photo."), frappe.ValidationError)

	content = upload.stream.read(finish_rules.MAX_PHOTO_BYTES + 1)
	file_name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
	refuse_with(finish_rules.photo_error(file_name, content, frappe.db.count(FILE, photo_filters(doc.name))))
	if not frappe.db.exists(FILE_DOCUMENT_TYPE, PHOTO_KIND):
		frappe.throw(_("Photos are not set up on this site. Ask the office."), frappe.ValidationError)

	frappe.get_doc(
		{
			"doctype": FILE,
			"file_name": file_name,
			"attached_to_doctype": TASK,
			"attached_to_name": doc.name,
			"content": content,
			"is_private": 1,
			"document_type": PHOTO_KIND,
		}
	).save(ignore_permissions=True)

	return {"photos": photos_of(doc.name)}


@frappe.whitelist(methods=["POST"])
def delete_photo(task: str, file: str) -> dict:
	"""Deletes a photo of the job that the caller added, while the job is not finished. Returns the job's photos."""
	doc = open_job(task)
	owner = frappe.db.get_value(FILE, {**photo_filters(doc.name), "name": file}, "owner")
	if owner != frappe.session.user:
		frappe.throw(_("You may delete only the photos you added to this job."), frappe.PermissionError)

	frappe.delete_doc(FILE, file, ignore_permissions=True)

	return {"photos": photos_of(doc.name)}
