# License: MIT
"""The calls of the Contractor Explorer page and of Book visit, the contractor picker of a visit (Task).

A contractor is a Supplier in the contractor group (Support Settings). The person who books a visit may not read
Suppliers, so the explorer lets in a user who may read Suppliers, or may edit visits.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, format_datetime

from hub_erp.service.contractors import explorer, offers, rules, settings
from hub_erp.service.offer_rules.names import RULE
from hub_erp.shared.like import like_contains

TASK = "Task"
SUPPLIER = "Supplier"
PAGE = "contractor-explorer"


def check_access() -> None:
	if frappe.has_permission(SUPPLIER, "read") or frappe.has_permission(TASK, "write"):
		return
	frappe.throw(_("You may not read the contractors."), frappe.PermissionError)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def rule_query(doctype, txt, searchfield, start, page_len, filters):
	"""The Link search of the explorer's Assignment Rule filter: the names of the "Offer in Turn" rules to contractors.
	Only a System Manager may read Assignment Rule, so this reads the names for anyone who may open the explorer."""
	if not frappe.get_doc("Page", PAGE).is_permitted():
		frappe.throw(_("You may not open the Contractor Explorer."), frappe.PermissionError)

	return frappe.get_all(
		RULE,
		filters={**rules.CONTRACTOR_RULES, "name": ("like", like_contains(txt or ""))},
		fields=["name"],
		order_by="name asc",
		limit_start=cint(start),
		limit_page_length=cint(page_len),
		as_list=True,
	)


@frappe.whitelist()
def get_columns() -> list[dict]:
	"""The grid's columns. `filterable`: a filter box under the heading; `sortable`: a click on the heading sorts."""
	check_access()
	columns = [
		("supplier_name", _("Contractor"), "Link", SUPPLIER, 220),
		("preferred", _("Preferred"), "Int", "", 110),
		("serves_area", _("Serves the Area"), "Data", "", 130),
		("distance", _("Distance"), "Float", "", 100),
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

	`near` is a typed address or postal code; each row's `distance` is from there, else from the visit (`task`), to the
	contractor's office, and each row has its office's `lat` and `lng` for the map.

	Returns `rows`, `total`, `next_start` (None on the last page), `max_page_length`, the `hours` the estimates count, and the
	contractor `group` (blank when Support Settings names none, and then there are no rows), and the `rule` that ranked; the
	Near place (`origin`), whether a typed Near was found (`near_found`), and the `distance_unit`.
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
def book_visit(
	task: str,
	contractor: str | None = None,
	no_contractor_reason: str | None = None,
	estimate_hours: float | str | None = None,
) -> dict:
	"""Offers the visit to a contractor, or writes why no contractor can take it.

	With a contractor, the visit is not booked yet: the contractor gets an Assignment Offer, to accept or decline in Field
	Service (`offers.offer_to`). The offer has the reply time of the assignment rule the visit matches, and, with no rule,
	2 days. When it is declined or runs out: with a rule whose `auto_assign` is off, or with no rule, the visit goes back
	to a person (Needs a Person); with a rule whose `auto_assign` is on, the rule's `after_limit` decides. An open offer is Withdrawn, and the visit's Contractor Assignment is "Offered". A visit that already has a
	contractor is refused: clear its Contractor first. When the contractor accepts, the Notification "Contractor job
	accepted" emails the job (`offer_notification.py`); this call sends no email. When it accepts, ERPNext makes a Purchase
	Order for the visit (`purchase_order.py`).

	`estimate_hours`: the hours the offer estimates (the Hours of the picker); with none, those of Support Settings. They
	are the hours of the pay the contractor sees and of the Purchase Order of its Accept. A rule's cap on the estimate does
	not bind a person's offer.

	With a reason, the Contractor is cleared, the reason is written, and the visit's Contractor Assignment is "Booked by a
	Person". Returns `{task, contractor, reply_by}`: the contractor offered, and until when it may answer, as the user reads it.
	"""
	reason = (no_contractor_reason or "").strip()
	if bool(contractor) == bool(reason):
		frappe.throw(_("Pick a contractor, or say why no contractor can take the visit."))
	hours = flt(estimate_hours)
	if estimate_hours not in (None, "") and hours <= 0:
		frappe.throw(_("The estimated hours must be more than 0."))
	visit = frappe.get_doc(TASK, task)
	visit.check_permission("write")
	if contractor:
		check_contractor(contractor)
		if visit.contractor:
			frappe.throw(
				_("{0} has this visit. Clear its Contractor first, then book it again.").format(
					visit.contractor
				)
			)
	visit.contractor = None
	visit.no_contractor_reason = None if contractor else reason
	visit.assignment_status = offers.OFFERED if contractor else offers.BOOKED
	visit.assignment_note = None
	if not contractor:
		offers.withdraw_open(visit.name, _("{0} booked the visit.").format(frappe.session.user))
	visit.save()
	offer = offers.offer_to(visit, contractor, hours or None) if contractor else None
	return {
		"task": visit.name,
		"contractor": contractor or "",
		"reply_by": format_datetime(offer.reply_by) if offer else "",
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
