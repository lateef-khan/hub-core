# License: MIT
"""Intake and order: a customer's report on an Issue, and the Warranty Claim that serves it.

- An Issue names the unit (`serial_no`). Its form, and the claim's, show what the coverage of that unit says
  (`coverage_of`, the one rule `coverage.resolve`).
- "Warranty Claim" on an Issue (`make_warranty_claim`) opens a claim with the Issue's customer, unit and text.
- A new claim, or one whose unit changes, takes the answer of the coverage for its two checks `parts_covered`
  and `labor_covered` (`fill_coverage`). They are the person's to change after that, as Odoo's
  `under_warranty` is. The browser shows the same answer as soon as the unit is typed (`warranty_claim.js`).
"""

import frappe
from frappe import _
from frappe.utils import escape_html, formatdate

from hub_erp.service import coverage
from hub_erp.service.types.coverage_answer import CoverageAnswer

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SERIAL_NO = "Serial No"


@frappe.whitelist()
def coverage_of(serial_no: str, on_date: str | None = None) -> dict:
	"""What the coverage of a unit says on a day: the two answers and the sentence the forms show."""
	if not any(frappe.has_permission(doctype, "read") for doctype in (ISSUE, WARRANTY_CLAIM)):
		frappe.throw(
			_("You need to read Issues or Warranty Claims to see a unit's coverage."), frappe.PermissionError
		)
	answer = coverage.resolve(serial_no, on_date)
	return {
		"parts_covered": int(answer.parts_covered),
		"labor_covered": int(answer.labor_covered),
		"line": coverage_line(answer),
	}


def coverage_line(answer: CoverageAnswer) -> str:
	"""One sentence for parts and one for labor: covered until a date, ended on a date, or not covered."""
	return " ".join(
		(
			_period_line(_("Parts"), answer.parts_covered, answer.parts_covered_until),
			_period_line(_("Labor"), answer.labor_covered, answer.labor_covered_until),
		)
	)


def _period_line(kind: str, covered: bool, until) -> str:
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


def check_parts(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: a part row needs a quantity."""
	for row in doc.get("parts"):
		if not row.qty or row.qty <= 0:
			frappe.throw(_("Row {0}: Qty of {1} must be more than 0.").format(row.idx, row.item_code))


@frappe.whitelist()
def make_warranty_claim(source_name: str, target_doc=None):
	"""Opens a Warranty Claim for an Issue, like ERPNext's "Task" button. The claim keeps the `issue` link.

	A claim needs a customer: the Issue's, else the one the unit's coverage last named."""
	issue = frappe.get_doc(ISSUE, source_name)
	issue.check_permission("read")
	frappe.has_permission(WARRANTY_CLAIM, "create", throw=True)
	claim = frappe.new_doc(WARRANTY_CLAIM)
	claim.update(
		{
			"issue": issue.name,
			"serial_no": issue.serial_no,
			"item_code": issue.item_code,
			"customer": issue.customer
			or (issue.serial_no and frappe.db.get_value(SERIAL_NO, issue.serial_no, "customer")),
			"company": issue.company or frappe.defaults.get_user_default("Company"),
			"complaint": issue.description or escape_html(issue.subject or ""),
			"complaint_raised_by": issue.raised_by,
		}
	)
	fill_coverage(claim)
	return claim


def issue_dashboard(data):
	"""The `override_doctype_dashboards` hook of Issue: its Connections list the claims made from it."""
	data.setdefault("transactions", []).append({"label": _("Service"), "items": [WARRANTY_CLAIM]})
	return data
