# License: MIT
"""Intake and order: a customer's report on an Issue, and the Warranty Claim that serves it.

- An Issue names the unit (`serial_no`). Its form, and the claim's, show what the coverage of that unit says
  (`coverage_of`, the one rule `coverage.resolve`).
- "Warranty Claim" on an Issue (`make_warranty_claim`) opens a claim with the Issue's customer, unit and text.
- A new claim, or one whose unit changes, takes the answer of the coverage for its two checks `parts_covered`
  and `labor_covered` (`fill_coverage`). They are the person's to change after that, as Odoo's
  `under_warranty` is. The browser shows the same answer as soon as the unit is typed, and keeps the checks
  read-only until that answer is saved (`warranty_claim.js`).
- A part line falls under the Warranty Component that lists its Item's Item Group, or the nearest group above it (none:
  the default Parts, `terms.component_of_item`); the line's `warranty_component` shows it (`fill_part_components`). A new
  line starts Covered as the coverage says of that component on the claim's day (`part_coverage`, `rule.part_covered`); a
  claim with no unit has no coverage, so its line starts as its Parts Covered says. A person can change it.
- The Issue is Resolved when its last open work is over: the last of its claims is Closed or Cancelled
  (`resolve_issue_of`), or the last of its RMAs is Completed or Cancelled (`resolve_issue_of_rma`), so the case does
  not stay open after the work is done. A Draft RMA is not open work.
  ERPNext's own Maintenance Visit closes a claim with no hooks, so its submit asks the same question afterwards
  (`on_maintenance_visit_submit`).
  A claim that its parts closed opens again when a cancelled shipment leaves a part unshipped; its Resolved Issue is
  open again with it (`reopen_issue`).
- An Issue's Conversation (`conversation_url`) is an http or https web address (`check_conversation_url`).
- An Issue that names a unit and no customer is the unit's owner's (`fill_customer_from_unit`), so a case made from a
  unit ("Issue +" on a Serial No) is not left without its customer.
"""

from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.utils import escape_html, formatdate

from hub_erp.service import coverage, rule, terms
from hub_erp.service.types.coverage_answer import CoverageAnswer

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
RMA = "RMA"
CLOSED = "Closed"
CANCELLED = "Cancelled"
RESOLVED = "Resolved"
OPEN = "Open"
# The statuses of an RMA that is not open work: not started, or over (`rma/rule.py`).
RMA_NOT_OPEN = ("Draft", "Completed", "Cancelled")


@frappe.whitelist()
def coverage_of(serial_no: str, on_date: str | None = None) -> dict:
	"""What the coverage of a unit says on a day: the two answers, `covered` (whether it covers any component), `line`
	(the coverage in one sentence) and `view`, what the forms draw (`coverage.view`)."""
	_check_coverage_reader()
	answer = coverage.resolve(serial_no, on_date)
	return {
		"parts_covered": int(answer.parts_covered),
		"labor_covered": int(answer.labor_covered),
		"covered": int(answer.any_covered),
		"line": coverage_line(answer),
		"view": coverage.view(answer),
	}


@frappe.whitelist()
def part_coverage(
	serial_no: str | None,
	item_code: str,
	on_date: str | None = None,
	parts_covered: int | str | None = None,
) -> dict:
	"""Whether a part line of `item_code` starts Covered on a claim of the unit `serial_no` on `on_date`
	(`rule.part_covered`). `parts_covered` is the claim's own Parts Covered, for a claim with no unit. Returns the
	part's `warranty_component` and `covered`."""
	_check_coverage_reader()
	component = terms.component_of_item(item_code)
	if not serial_no:
		return {"warranty_component": component, "covered": int(bool(int(parts_covered or 0)))}
	answer = coverage.resolve(serial_no, on_date)
	return {"warranty_component": component, "covered": int(rule.part_covered(answer, component))}


def _check_coverage_reader() -> None:
	if not any(frappe.has_permission(doctype, "read") for doctype in (ISSUE, WARRANTY_CLAIM)):
		frappe.throw(
			_("You need to read Issues or Warranty Claims to see a unit's coverage."), frappe.PermissionError
		)


def coverage_line(answer: CoverageAnswer) -> str:
	"""One sentence for parts, one for labor and one for each other component the coverage names: covered until a
	date, for life, ended on a date, or not covered."""
	return " ".join(
		(
			_period_line(_("Parts"), answer.parts_covered, answer.parts_covered_until, answer.parts_lifetime),
			_period_line(_("Labor"), answer.labor_covered, answer.labor_covered_until, answer.labor_lifetime),
			*(
				_period_line(part.component, part.covered, part.covered_until, part.lifetime)
				for part in answer.components
			),
		)
	)


def _period_line(kind: str, covered: bool, until, lifetime: bool = False) -> str:
	if lifetime:
		return _("{0}: lifetime.").format(kind)
	if covered:
		return _("{0} covered until {1}.").format(kind, formatdate(until))
	if until:
		return _("{0} coverage ended on {1}.").format(kind, formatdate(until))
	return _("{0} not covered.").format(kind)


def fill_coverage(doc, method=None) -> None:
	"""The `before_validate` hook of Warranty Claim: takes the coverage's answer on the day of the complaint when
	the claim is new or its unit has changed. Later saves keep what a person set."""
	if doc.serial_no and (doc.is_new() or doc.has_value_changed("serial_no")):
		answer = coverage.resolve(doc.serial_no, doc.complaint_date)
		doc.parts_covered = int(answer.parts_covered)
		doc.labor_covered = int(answer.labor_covered)


def fill_part_components(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: each part line shows the Warranty Component its Item falls under."""
	for row in doc.get("parts") or []:
		row.warranty_component = terms.component_of_item(row.item_code) if row.item_code else None


def check_parts(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: a part row needs a quantity."""
	for row in doc.get("parts"):
		if not row.qty or row.qty <= 0:
			frappe.throw(_("Row {0}: Qty of {1} must be more than 0.").format(row.idx, row.item_code))


def fill_customer_from_unit(doc, method=None) -> None:
	"""The `before_validate` hook of Issue: an Issue with a unit and no customer takes the unit's owner
	(`Serial No.customer`, which the delivery and `coverage.restamp` keep). A unit with no owner leaves it empty."""
	if doc.get("customer") or not doc.get("serial_no"):
		return
	customer = frappe.db.get_value("Serial No", doc.serial_no, "customer")
	if customer:
		doc.customer = customer


def check_conversation_url(doc, method=None) -> None:
	"""The `validate` hook of Issue: the Conversation is empty or an http or https web address. Frappe shows a stored
	URL as a link, so a `javascript:` value would run when a person clicks it."""
	url = (doc.get("conversation_url") or "").strip()
	if not url:
		return
	parts = urlsplit(url)
	if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
		frappe.throw(_("Conversation must be a web address that starts with http:// or https://."))


@frappe.whitelist()
def make_warranty_claim(source_name: str, target_doc=None):
	"""Opens a Warranty Claim for an Issue, like ERPNext's "Task" button. The claim keeps the `issue` link."""
	issue = frappe.get_doc(ISSUE, source_name)
	issue.check_permission("read")
	frappe.has_permission(WARRANTY_CLAIM, "create", throw=True)
	claim = frappe.new_doc(WARRANTY_CLAIM)
	claim.update(
		{
			"issue": issue.name,
			"serial_no": issue.serial_no,
			"item_code": issue.item_code,
			"customer": issue.customer,
			"company": issue.company or frappe.defaults.get_user_default("Company"),
			"complaint": issue.description or escape_html(issue.subject or ""),
			"complaint_raised_by": issue.raised_by,
		}
	)
	fill_coverage(claim)
	return claim


def open_claim_of(issue: str) -> str | None:
	"""The name of the Issue's newest Warranty Claim that is not Closed or Cancelled, if it has one."""
	names = frappe.get_all(
		WARRANTY_CLAIM,
		filters={"issue": issue, "status": ("not in", (CLOSED, CANCELLED))},
		order_by="creation desc",
		limit=1,
		pluck="name",
	)
	return names[0] if names else None


def resolve_issue_of(claim, method=None) -> None:
	"""The `on_update` hook of Warranty Claim, and the call a visit makes when it closes the claim: when this claim
	is Closed or Cancelled, its Issue may be Resolved (`resolve_issue`).

	`claim` is the document, or its name when the claim was closed straight in the database. A document that did
	not just change its status is left alone, so reopening an Issue by hand is not undone by the next edit of a
	Closed claim."""
	if not isinstance(claim, str) and not claim.has_value_changed("status"):
		return
	name = claim if isinstance(claim, str) else claim.name
	issue_name, status = frappe.db.get_value(WARRANTY_CLAIM, name, ["issue", "status"])
	if not issue_name or status not in (CLOSED, CANCELLED):
		return
	resolve_issue(
		issue_name,
		WARRANTY_CLAIM,
		name,
		_("Resolved: its last Warranty Claim, {0}, is {1}.").format(name, _(status)),
	)


def resolve_issue_of_rma(rma_name: str, status: str = "Completed") -> None:
	"""The call an RMA makes when it becomes Completed (`rma/lines.refresh`) or Cancelled (its `on_cancel`): its Issue
	may be Resolved."""
	issue_name = frappe.db.get_value(RMA, rma_name, "issue")
	if issue_name:
		resolve_issue(
			issue_name, RMA, rma_name, _("Resolved: its last RMA, {0}, is {1}.").format(rma_name, _(status))
		)


def resolve_issue(issue_name: str, doctype: str, name: str, note: str) -> None:
	"""The Issue becomes Resolved when no work of it other than `name` is still open: no Warranty Claim that is not
	Closed or Cancelled, and no RMA past Draft that is not Completed or Cancelled. ERPNext then closes a Resolved Issue by itself
	after the days in Support Settings. An Issue that is already Resolved or Closed stays. The Issue is saved with the
	system's rights, since the person who finishes the work may not edit Issues."""
	if has_open_work(issue_name, doctype, name):
		return
	issue = frappe.get_doc(ISSUE, issue_name)
	if issue.status in (RESOLVED, CLOSED):
		return
	issue.status = RESOLVED
	issue.flags.ignore_permissions = True
	issue.save()
	issue.add_comment("Info", note)


def reopen_issue(issue_name: str, note: str) -> None:
	"""A Resolved Issue is Open again, saved as `resolve_issue` saved it, with the system's rights and a note. An Issue
	that is not Resolved stays: a Closed one is over, and any other is open already."""
	issue = frappe.get_doc(ISSUE, issue_name)
	if issue.status != RESOLVED:
		return
	issue.status = OPEN
	issue.flags.ignore_permissions = True
	issue.save()
	issue.add_comment("Info", note)


def has_open_work(issue_name: str, doctype: str, name: str) -> bool:
	"""Whether the Issue has a claim or an RMA, other than `name` of `doctype`, whose work is not over."""
	others = {"name": ("!=", name)}
	return bool(
		frappe.db.exists(
			WARRANTY_CLAIM,
			{
				"issue": issue_name,
				**(others if doctype == WARRANTY_CLAIM else {}),
				"status": ("not in", (CLOSED, CANCELLED)),
			},
		)
		or frappe.db.exists(
			RMA,
			{"issue": issue_name, **(others if doctype == RMA else {}), "status": ("not in", RMA_NOT_OPEN)},
		)
	)


def on_maintenance_visit_submit(doc, method=None) -> None:
	"""The `on_submit` hook of Maintenance Visit. ERPNext's visit writes its result to each Warranty Claim it serves
	with `db_update`, which runs no hook of the claim, so a claim it closed would leave its Issue open. This runs after
	that write and resolves the Issue of each claim it closed, as a Task visit does."""
	for purpose in doc.get("purposes") or []:
		if purpose.get("prevdoc_doctype") == WARRANTY_CLAIM and purpose.get("prevdoc_docname"):
			resolve_issue_of(purpose.prevdoc_docname)


def issue_dashboard(data):
	"""The `override_doctype_dashboards` hook of Issue: its Connections list the claims made from it."""
	data.setdefault("transactions", []).append({"label": _("Service"), "items": [WARRANTY_CLAIM, "RMA"]})
	data.setdefault("non_standard_fieldnames", {}).update({WARRANTY_CLAIM: "issue", "RMA": "issue"})
	return data
