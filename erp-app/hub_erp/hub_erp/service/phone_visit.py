# License: MIT
"""The calls behind Field Service, the website page `/field-service` (`www/field-service.html`, `frontend/`). The page
says "job"; ERPNext keeps "visit".

It has no data of its own. A visit is the Task of `visits.py`, and the page reads and writes the fields the Task form
does, with the caller's own rights, so the hooks of `visits.py` still move the claim and its Issue.

- `my_visits`: the open visits assigned to the caller, in groups: today, earlier days, later days, and no day. The one
  search box (customer, serial, claim) narrows it.
- `done_visits`: the finished visits assigned to the caller, newest first, a page at a time, and the visits the office
  took away from the caller (see below).
- `get_visit`: one visit with what the technician needs on site: the customer's phone, the address and a maps link, the
  unit and its coverage, the problem, the claim's parts, and the hours logged.
- `start_visit`: the visit is Working, which puts its claim in Work In Progress.
- `log_time`: the timer's result, one row of a Timesheet on the visit. The caller's draft Timesheet of the visit takes
  it when there is one, so a day of stops and starts is one Timesheet.
- `complete_visit`: the visit is Completed with its Completion Status, Work Done and the customer's signature.

A visit is a Task that serves a Warranty Claim or a Maintenance Schedule row. The customer's phone and address are read
with the caller's rights and left out when the caller may not read them (Maintenance User may read the Address and the
Contact; see docs/service/rights-by-screen.md).

A visit taken away from the caller is one whose ERPNext assignment (the ToDo) to the caller was Cancelled, as it is when
the office assigns it to someone else or cancels the Task, and which the caller has no other live assignment to. The Task
goes on for whoever has it. The caller sees it only in Done, as Cancelled, with no customer, address, unit, problem or
parts, and may not start or complete it.
"""

import re
from datetime import datetime
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, strip_html_tags, today

from hub_erp.geolocation.geocoding.points import points_of
from hub_erp.geolocation.types.point import Point
from hub_erp.service import coverage, visits
from hub_erp.service.customer_summary import address_line, contact_of

TASK = "Task"
CLAIM = "Warranty Claim"
TIMESHEET = "Timesheet"
TIME_ROW = "Timesheet Detail"
ADDRESS = "Address"

DONE = (visits.COMPLETED, visits.CANCELLED)
COMPLETION_STATUSES = (visits.PARTIAL, visits.FULL)
# What Frappe's Signature field stores: a PNG as a data URL. A phone's pad is far below the cap.
SIGNATURE_PREFIX = "data:image/png;base64,"
MAX_SIGNATURE_LENGTH = 400_000
MAX_SESSION_HOURS = 24

# The finished jobs come this many at a time, as the list is scrolled.
PAGE_SIZE = 20
# The ToDo of a finished job is still Open, or Closed when a person closed it; a Cancelled one is not the caller's job.
ASSIGNED = ("Open", "Closed")
TAKEN_AWAY = "Cancelled"
SEARCH_RESULT_LIMIT = 50
IS_A_VISIT = [
	[TASK, "warranty_claim", "is", "set"],
	[TASK, "maintenance_schedule_detail", "is", "set"],
]

GROUPS = (
	("today", "Today"),
	("earlier", "Earlier"),
	("later", "Later"),
	("unscheduled", "No day planned"),
)
LIST_FIELDS = [
	"name",
	"subject",
	"status",
	"exp_start_date",
	"exp_end_date",
	"customer",
	"service_address",
	"serial_no",
	"item_code",
	"warranty_claim",
	"completion_status",
]


@frappe.whitelist()
def my_visits(search: str | None = None) -> dict:
	"""The caller's open visits, grouped by the day they are planned for. `groups` holds only the groups that have a visit.
	`search` keeps the visits of a customer, serial or claim that contains it."""
	frappe.has_permission(TASK, "read", throw=True)

	names = matching(assigned_names(("Open",)), search)
	rows = (
		frappe.get_list(
			TASK,
			filters={"name": ("in", names), "status": ("not in", DONE)},
			or_filters=IS_A_VISIT,
			fields=LIST_FIELDS,
			order_by="exp_start_date asc, creation asc",
			limit=100,
		)
		if names
		else []
	)
	cards = describe_visits(rows)
	by_group = {key: [] for key, _label in GROUPS}
	for card in cards:
		by_group[group_of(card["exp_start_date"])].append(card)

	return {
		"groups": [
			{"key": key, "label": _(label), "visits": by_group[key]} for key, label in GROUPS if by_group[key]
		]
	}


@frappe.whitelist()
def done_visits(start: int = 0, search: str | None = None) -> dict:
	"""The caller's finished visits and the visits taken away from them, the last one completed first, `PAGE_SIZE` from the
	`start`th. `has_more` says there are more after this page."""
	frappe.has_permission(TASK, "read", throw=True)

	live = assigned_names(ASSIGNED)
	gone = [name for name in assigned_names((TAKEN_AWAY,)) if name not in live]
	names = matching(live, search)
	finished = (
		frappe.get_list(
			TASK,
			filters={"name": ("in", names), "status": ("in", DONE)},
			or_filters=IS_A_VISIT,
			pluck="name",
		)
		if names
		else []
	)
	names = finished + matching(gone, search)
	rows = (
		frappe.get_list(
			TASK,
			filters={"name": ("in", names)},
			or_filters=IS_A_VISIT,
			fields=LIST_FIELDS,
			order_by="completed_on desc, name desc",
			limit_start=max(cint(start), 0),
			limit_page_length=PAGE_SIZE + 1,
		)
		if names
		else []
	)
	cards = [
		taken_away_card(card) if card["name"] in gone else card for card in describe_visits(rows[:PAGE_SIZE])
	]

	return {"visits": cards, "has_more": len(rows) > PAGE_SIZE}


def taken_away_card(card: dict) -> dict:
	"""A list card of a visit taken away: its number and model, Cancelled, and nothing of the customer or the unit."""
	return {
		**card,
		"status": visits.CANCELLED,
		"completion_status": None,
		"customer": None,
		"customer_name": None,
		"address": None,
		"lat": None,
		"lng": None,
		"label": card.get("subject"),
		"serial_no": None,
		"warranty_claim": None,
		"components": None,
	}


def taken_away(task: str) -> bool:
	"""Whether the visit was taken away from the caller: a Cancelled assignment to them, and no live one."""
	statuses = set(
		frappe.get_all(
			"ToDo",
			filters={"reference_type": TASK, "reference_name": task, "allocated_to": frappe.session.user},
			pluck="status",
		)
	)

	return TAKEN_AWAY in statuses and not statuses & set(ASSIGNED)


def assigned_names(todo_statuses: tuple[str, ...]) -> list[str]:
	"""The Tasks ERPNext's Assign To (a ToDo) gave the caller."""
	return frappe.get_all(
		"ToDo",
		filters={
			"reference_type": TASK,
			"allocated_to": frappe.session.user,
			"status": ("in", todo_statuses),
		},
		pluck="reference_name",
	)


def matching(names: list[str], search: str | None) -> list[str]:
	"""The Tasks of `names` whose customer (its name too), serial no or warranty claim contains `search`, as the caller may
	read them. All of `names` when there is no search."""
	text = (search or "").strip()
	if not text or not names:
		return names
	like = f"%{text}%"
	or_filters = [
		[TASK, "customer", "like", like],
		[TASK, "serial_no", "like", like],
		[TASK, "warranty_claim", "like", like],
	]
	if frappe.has_permission("Customer", "read"):
		customers = frappe.get_list(
			"Customer",
			filters={"customer_name": ("like", like)},
			pluck="name",
			limit=SEARCH_RESULT_LIMIT,
		)
		if customers:
			or_filters.append([TASK, "customer", "in", customers])

	return frappe.get_list(TASK, filters={"name": ("in", names)}, or_filters=or_filters, pluck="name")


def group_of(start, on_day=None) -> str:
	"""Which group a visit planned for `start` belongs to, on `on_day` (today when not given)."""
	if not start:
		return "unscheduled"
	day, now = getdate(start), getdate(on_day or today())
	return "today" if day == now else "earlier" if day < now else "later"


def describe_visits(rows: list) -> list[dict]:
	"""The list rows with the names the technician reads: the customer, the address on one line, the unit, and the
	claim's coverage. Each is read for all rows at once and left out when the caller may not read it."""
	customers = names_of("Customer", "customer_name", {row.customer for row in rows})
	items = names_of("Item", "item_name", {row.item_code for row in rows})
	claims = claim_flags({row.warranty_claim for row in rows})
	places = points_of(row.service_address for row in rows) if frappe.has_permission(ADDRESS, "read") else {}

	return [
		{
			**dict(row),
			"customer_name": customers.get(row.customer) or row.customer,
			"address": place_of(row.service_address),
			**point_fields(places.get(row.service_address)),
			"label": customers.get(row.customer) or row.customer or row.subject,
			"item_name": items.get(row.item_code) or row.item_code,
			"components": claims.get(row.warranty_claim),
		}
		for row in rows
	]


def point_fields(point: Point | None) -> dict:
	"""Where a visit's pin goes on the map (`lat`, `lng`): its Address's point, none when it has no point."""
	return {"lat": point.lat if point else None, "lng": point.lng if point else None}


def point_at(address: str | None) -> dict:
	"""`point_fields` of one Address, none when the caller may not read Addresses."""
	if not address or not frappe.has_permission(ADDRESS, "read"):
		return point_fields(None)

	return point_fields(points_of([address]).get(address))


def names_of(doctype: str, field: str, names: set) -> dict:
	names = {name for name in names if name}
	if not names or not frappe.has_permission(doctype, "read"):
		return {}
	return dict(
		frappe.get_list(doctype, filters={"name": ("in", list(names))}, fields=["name", field], as_list=True)
	)


def claim_flags(names: set) -> dict:
	names = {name for name in names if name}
	if not names or not frappe.has_permission(CLAIM, "read"):
		return {}
	rows = frappe.get_list(
		CLAIM, filters={"name": ("in", list(names))}, fields=["name", "serial_no", "complaint_date"]
	)
	return {row.name: components_of(row) for row in rows}


def components_of(claim) -> list[dict]:
	"""What the unit's coverage says, a row for each component, on the claim's Issue Date (`coverage.component_rows`).
	Empty: the claim names no unit, or the unit has no coverage."""
	if not claim.serial_no:
		return []
	return coverage.component_rows(coverage.resolve(claim.serial_no, claim.complaint_date).components)


def place_of(address: str | None) -> str | None:
	if not address or not frappe.has_permission(ADDRESS, "read"):
		return None
	return address_line(address)


@frappe.whitelist()
def get_visit(task: str) -> dict:
	"""One visit, for the visit screen. The caller needs read rights on the Task."""
	doc = visit_of(task, "read")
	if taken_away(task):
		return taken_away_visit(doc)

	claim = claim_of(doc)
	hidden: list[str] = []
	customer = contact_of(doc.customer, hidden) if doc.customer else {}
	address = place_of(doc.service_address) or customer.get("address")
	phone = customer.get("phone")
	return {
		"name": doc.name,
		"subject": doc.subject,
		"status": doc.status,
		"exp_start_date": doc.exp_start_date,
		"exp_end_date": doc.exp_end_date,
		"customer": doc.customer,
		"customer_name": customer.get("customer_name") or doc.customer,
		"phone": phone,
		"tel": tel_number(phone),
		"address": address,
		"maps_url": maps_url(address),
		**point_at(doc.service_address or customer_address(doc.customer)),
		"label": customer.get("customer_name") or doc.customer or doc.subject,
		"serial_no": doc.serial_no,
		"item_code": doc.item_code,
		"item_name": frappe.db.get_value("Item", doc.item_code, "item_name") if doc.item_code else None,
		"warranty_claim": doc.warranty_claim,
		"components": components_of(claim) if claim else None,
		"problem": strip_html_tags((claim.complaint if claim else None) or doc.description or "").strip(),
		"parts": parts_of(doc, claim),
		"hours_logged": hours_logged(doc.name),
		"completion_status": doc.completion_status,
		"completion_statuses": list(COMPLETION_STATUSES),
		"work_done": doc.work_done,
		"signed_by": doc.signed_by,
		"signed": bool(doc.customer_signature),
		"is_done": doc.status in DONE,
		"can_write": frappe.has_permission(TASK, "write", doc=doc),
	}


def customer_address(customer: str | None) -> str | None:
	"""The Customer's primary Address, where a visit with no Service Address takes place."""
	return frappe.db.get_value("Customer", customer, "customer_primary_address") if customer else None


def taken_away_visit(doc) -> dict:
	"""What the visit screen shows of a visit taken away from the caller: Cancelled, its number and model."""
	return {
		"name": doc.name,
		"subject": doc.subject,
		"status": visits.CANCELLED,
		"exp_start_date": doc.exp_start_date,
		"exp_end_date": doc.exp_end_date,
		"customer": None,
		"customer_name": None,
		"phone": None,
		"tel": None,
		"address": None,
		"maps_url": None,
		"lat": None,
		"lng": None,
		"label": doc.subject,
		"serial_no": None,
		"item_code": doc.item_code,
		"item_name": frappe.db.get_value("Item", doc.item_code, "item_name") if doc.item_code else None,
		"warranty_claim": None,
		"components": None,
		"problem": "",
		"parts": [],
		"hours_logged": 0,
		"completion_status": None,
		"completion_statuses": list(COMPLETION_STATUSES),
		"work_done": None,
		"signed_by": None,
		"signed": False,
		"is_done": True,
		"can_write": False,
		"details_hidden": True,
	}


def visit_of(task: str, ptype: str):
	"""The Task when it is a visit and the caller has the right. A visit taken away from the caller may not be written."""
	doc = frappe.get_doc(TASK, task)
	doc.check_permission(ptype)
	if not (doc.warranty_claim or doc.maintenance_schedule_detail):
		frappe.throw(_("{0} is not a service visit.").format(task), frappe.ValidationError)
	if ptype == "write" and taken_away(task):
		frappe.throw(_("{0} was taken away from you.").format(task), frappe.PermissionError)
	return doc


def claim_of(doc):
	"""The visit's Warranty Claim, when it has one and the caller may read it."""
	if doc.warranty_claim and frappe.has_permission(CLAIM, "read", doc=doc.warranty_claim):
		return frappe.get_doc(CLAIM, doc.warranty_claim)
	return None


def parts_of(doc, claim) -> list[dict]:
	"""The claim's Parts rows, as the claim keeps them. A row names the visit that used it; one with no visit belongs to
	every visit of the claim."""
	if not claim:
		return []
	return [
		{
			"action": row.action,
			"item_code": row.item_code,
			"item_name": row.item_name,
			"qty": flt(row.qty),
			"covered": cint(row.covered),
			"this_visit": row.task == doc.name,
		}
		for row in claim.get("parts")
		if row.task in (None, "", doc.name)
	]


def hours_logged(task: str) -> float:
	rows = frappe.get_all(
		TIME_ROW, filters={"task": task, "parenttype": TIMESHEET, "docstatus": ("<", 2)}, pluck="hours"
	)
	return round(sum(flt(hours) for hours in rows), 2)


def tel_number(phone: str | None) -> str | None:
	"""A phone number for a `tel:` link: its digits, and a leading plus."""
	if not phone:
		return None
	number = re.sub(r"[^\d]", "", phone)
	return ("+" if phone.strip().startswith("+") else "") + number if number else None


def maps_url(address: str | None) -> str | None:
	"""The web directions to the address, with no key (Google's own URL scheme): Navigate on a computer, which has no map
	app of its own. A phone builds its own link from the job's point (frontend `lib/navigate.js`)."""
	if not address:
		return None
	return "https://www.google.com/maps/dir/?api=1&destination=" + quote(" ".join(address.split()), safe="")


@frappe.whitelist()
def start_visit(task: str) -> dict:
	"""The technician starts the timer: an Open visit becomes Working, and so its claim is Work In Progress. A visit
	already Working, or finished, stays as it is."""
	doc = visit_of(task, "write")
	if doc.status in ("Open", "Overdue", "Pending Review"):
		doc.status = "Working"
		doc.save()
	return {"status": doc.status, "started_at": get_datetime().isoformat()}


@frappe.whitelist()
def log_time(task: str, started_at: str, ended_at: str | None = None, note: str | None = None) -> dict:
	"""Writes the timer's time as a row of a Timesheet on the visit, and returns the visit's hours."""
	doc = visit_of(task, "read")
	frappe.has_permission(TIMESHEET, "create", throw=True)
	start, end = get_datetime(started_at), get_datetime(ended_at)
	hours = hours_between(start, end)
	row = {
		"task": doc.name,
		"project": doc.project,
		"from_time": start,
		"to_time": end,
		"hours": hours,
		"description": note or None,
	}
	timesheet = draft_timesheet_of(doc.name)
	if timesheet:
		timesheet.append("time_logs", row)
	else:
		timesheet = frappe.get_doc(
			{
				"doctype": TIMESHEET,
				"company": doc.company,
				"employee": frappe.db.get_value(
					"Employee", {"user_id": frappe.session.user, "status": "Active"}
				),
				"time_logs": [row],
			}
		)
	timesheet.save()
	return {"timesheet": timesheet.name, "hours": hours, "hours_logged": hours_logged(doc.name)}


def hours_between(start: datetime, end: datetime) -> float:
	"""The hours from `start` to `end`: more than none, and not more than a day, so a timer left running overnight is
	refused and not billed."""
	hours = (end - start).total_seconds() / 3600
	if hours <= 0:
		frappe.throw(_("The visit's time must end after it starts."), frappe.ValidationError)
	if hours > MAX_SESSION_HOURS:
		frappe.throw(
			_("One timer cannot be longer than {0} hours. Ask the office to add the time instead.").format(
				MAX_SESSION_HOURS
			),
			frappe.ValidationError,
		)
	return round(hours, 4)


def draft_timesheet_of(task: str):
	"""The caller's draft Timesheet that already has a row for the visit."""
	found = frappe.get_all(
		TIMESHEET,
		filters={"docstatus": 0, "owner": frappe.session.user, "name": ("in", timesheets_with_row_of(task))},
		order_by="creation desc",
		limit=1,
		pluck="name",
	)
	return frappe.get_doc(TIMESHEET, found[0]) if found else None


def timesheets_with_row_of(task: str) -> list[str]:
	return frappe.get_all(
		TIME_ROW, filters={"task": task, "parenttype": TIMESHEET, "docstatus": 0}, pluck="parent"
	) or [""]


@frappe.whitelist()
def complete_visit(
	task: str,
	completion_status: str,
	work_done: str | None = None,
	signed_by: str | None = None,
	signature: str | None = None,
) -> dict:
	"""Completes the visit as the Task form does: Status Completed with its Completion Status, Work Done, the name of
	who signed and the signature. The Task's hook (`visits.on_task_update`) then closes or advances the claim, and
	`claims.resolve_issue_of` the Issue. Returns the visit as `get_visit` does."""
	doc = visit_of(task, "write")
	if doc.status in DONE:
		frappe.throw(_("{0} is already {1}.").format(task, _(doc.status)), frappe.ValidationError)
	if completion_status not in COMPLETION_STATUSES:
		frappe.throw(
			_("Say how the visit ended: {0}.").format(" / ".join(_(s) for s in COMPLETION_STATUSES)),
			frappe.MandatoryError,
		)
	doc.update(
		{
			"status": visits.COMPLETED,
			"completion_status": completion_status,
			"work_done": (work_done or "").strip() or None,
			"signed_by": (signed_by or "").strip() or None,
		}
	)
	if signature:
		doc.customer_signature = checked_signature(signature)
	doc.save()
	return get_visit(task)


def checked_signature(signature: str) -> str:
	"""The signature as the Signature field keeps it, when it is a PNG data URL of a size a pad makes."""
	if not signature.startswith(SIGNATURE_PREFIX) or len(signature) > MAX_SIGNATURE_LENGTH:
		frappe.throw(_("The signature is not a drawing the page made."), frappe.ValidationError)
	return signature
