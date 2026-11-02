# License: MIT
"""The calls of the Contractor Explorer page and of Book visit, the contractor picker of a visit (Task).

A contractor is a Supplier in the contractor group (Support Settings). The person who books a visit may not read
Suppliers, so the explorer lets in a user who may read Suppliers, or may edit visits.
"""

import frappe
from frappe import _
from frappe.email.doctype.email_template.email_template import get_email_template

from hub_erp.service.contractors import explorer, offers, rules, settings

TASK = "Task"
SUPPLIER = "Supplier"


def check_access() -> None:
	if frappe.has_permission(SUPPLIER, "read") or frappe.has_permission(TASK, "write"):
		return
	frappe.throw(_("You may not read the contractors."), frappe.PermissionError)


@frappe.whitelist()
def get_columns() -> list[dict]:
	"""The grid's columns. `filterable`: a filter box under the heading; `sortable`: a click on the heading sorts."""
	check_access()
	columns = [
		("supplier_name", _("Contractor"), "Link", SUPPLIER, 220),
		("preferred", _("Preferred"), "Int", "", 110),
		("serves_area", _("Serves the Area"), "Data", "", 130),
		("has_skills", _("Has the Skills"), "Check", "", 110),
		("missing_skills", _("Lacks"), "Data", "", 140),
		("left_out", _("Left Out By the Rule"), "Data", "", 170),
		("pricing", _("Labor Pricing"), "Data", "", 230),
		("estimate", _("Estimate"), "Currency", "", 110),
		("visit_fee", _("Visit Fee"), "Currency", "", 100),
		("hourly_rate", _("Per Hour"), "Currency", "", 100),
		("postal_code_prefixes", _("Postal Code Prefixes"), "Data", "", 160),
		("territories", _("Territories"), "Data", "", 160),
		("skills", _("Skills"), "Data", "", 160),
		("email_id", _("Email"), "Data", "", 200),
	]
	return [
		{
			"fieldname": fieldname,
			"label": label,
			"fieldtype": fieldtype,
			"options": options,
			"width": width,
			"filterable": fieldname in explorer.TEXT_COLUMNS,
			"sortable": fieldname in explorer.SORT_COLUMNS,
		}
		for fieldname, label, fieldtype, options, width in columns
	]


@frappe.whitelist()
def find_contractors(
	filters: str | dict | None = None,
	start: int | str = 0,
	page_length: int | str | None = None,
	sort_by: str | None = None,
	sort_order: str = "asc",
) -> dict:
	"""One page of the contractors, ranked for the visit the filters describe: those who serve its area first (its
	`postal_code` and `territory`), then those with every must-have skill it needs, then those with more of its
	nice-to-have skills, then by the estimate of a visit of `hours`. The skills are those of its model (`item_code`), the
	`skill` picked, and, for Book visit, the Required Skills of the visit (`task`). The `dealer`'s preferred contractors
	come first. The steps are those of the assignment rule picked (`rule`), else of the visit's rule, else every step on;
	the contractors a rule's step leaves out come last, with why. `labor_pricing`, `area_only` and `skilled_only` narrow
	the list, and so does the text under the column headings (`columns`, by column). `sort_by` is a column of
	`explorer.SORT_COLUMNS`, else the call is refused.

	Returns `rows`, `total`, `next_start` (None on the last page), `max_page_length`, the `hours` the estimates count, and the
	contractor `group` (blank when Support Settings names none, and then there are no rows), and the `rule` that ranked.
	"""
	check_access()
	chosen = explorer.parse_filters(filters)
	steps, rule = rules.steps_for(chosen)
	return explorer.page(chosen, int(start or 0), page_length, sort_by, sort_order, steps, rule)


@frappe.whitelist()
def picker_filters(task: str) -> dict:
	"""The filters Book visit opens the explorer with: the visit's postal code (of its Service Address), territory, model
	and the Customer whose preferred contractors rank first (`rules.preferred_party`), and the visit itself, whose Required Skills and assignment rule the ranking reads."""
	visit = frappe.get_doc(TASK, task)
	visit.check_permission("read")
	postal_code = rules.postal_code_of(visit)
	return {
		"postal_code": postal_code,
		"territory": visit.get("territory") or "",
		"item_code": visit.get("item_code") or "",
		"dealer": rules.preferred_party(visit, postal_code),
		"task": visit.name,
		"hours": settings.estimate_hours(),
	}


@frappe.whitelist()
def contractor_group() -> str:
	"""The contractor group of Support Settings, for the visit's Contractor field. Any Desk user may ask: it is a group
	name, and the person who books a visit may not read Support Settings."""
	return settings.contractor_group()


@frappe.whitelist()
def is_contractor_group(group: str) -> bool:
	"""Whether a Supplier of `group` is a contractor, for the Supplier form's Contractor section."""
	contractor_group = settings.contractor_group()
	return bool(group and contractor_group and group in explorer.groups_under(contractor_group))


@frappe.whitelist(methods=["POST"])
def book_visit(task: str, contractor: str | None = None, no_contractor_reason: str | None = None) -> dict:
	"""Writes the contractor that takes the visit, or why none does, on the visit, and sends the contractor the job.

	A booking by a person ends the offers of an assignment rule: an open offer is Withdrawn, and the visit's Contractor
	Assignment is "Booked by a Person". The save records an Accepted offer to the contractor booked (`offers.record_booking`). The email goes to the contractor's email (Supplier `email_id`, of its primary contact), made from the Email
	Template of Support Settings with the visit's fields, and is kept on the visit's timeline. With no template or no address, no email is sent. A site with no
	outgoing Email Account keeps the booking and says so in `email_problem`, so the person can tell the contractor another way.
	Returns `{task, contractor, emailed, email_problem}`.
	"""
	reason = (no_contractor_reason or "").strip()
	if bool(contractor) == bool(reason):
		frappe.throw(_("Pick a contractor, or say why no contractor can take the visit."))
	visit = frappe.get_doc(TASK, task)
	visit.check_permission("write")
	if contractor:
		check_contractor(contractor)
	visit.contractor = contractor or None
	visit.no_contractor_reason = None if contractor else reason
	visit.assignment_status = offers.BOOKED
	visit.assignment_note = None
	offers.withdraw_open(visit.name, _("{0} booked the visit.").format(frappe.session.user))
	visit.save()
	problem = send_job(visit, contractor) if contractor else None
	return {
		"task": visit.name,
		"contractor": visit.contractor or "",
		"emailed": problem == "",
		"email_problem": problem or "",
	}


def check_contractor(contractor: str) -> None:
	group, disabled = frappe.db.get_value(SUPPLIER, contractor, ["supplier_group", "disabled"]) or (
		None,
		None,
	)
	if not is_contractor_group(group):
		frappe.throw(_("{0} is not a contractor.").format(contractor))
	if disabled:
		frappe.throw(_("{0} is disabled.").format(contractor))


def send_job(visit, contractor: str) -> str | None:
	"""Sends the visit to the contractor. Returns "" when an email was queued, None when none is meant to be sent (no
	template or no address), and what went wrong when the site cannot send one."""
	template = settings.job_email_template()
	address = frappe.db.get_value(SUPPLIER, contractor, "email_id")
	if not template or not address:
		return None
	email = get_email_template(template, visit.as_dict())
	messages_before = len(frappe.local.message_log)
	try:
		frappe.sendmail(
			recipients=[address],
			subject=email["subject"],
			message=email["message"],
			reference_doctype=TASK,
			reference_name=visit.name,
		)
	except frappe.OutgoingEmailError:
		del frappe.local.message_log[messages_before:]
		return _("The job was not emailed: this site has no outgoing Email Account.")
	return ""
