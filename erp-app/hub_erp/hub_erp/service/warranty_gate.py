# License: MIT
"""The warranty gate: a line is free under the warranty only when the unit's coverage covers it, or when an approver
says so with a reason.

- **The claim** (`check_claim`, a `validate` hook of Warranty Claim). An Add line ticked Covered must be covered by the
  coverage on the claim's Issue Date: by its Item's own Warranty Component (`components.component_of`), else by the
  default Parts component. Parts Covered must be covered by the default Parts component, and Labor Covered by the default
  Labor component. Else the save is refused with the reason in words. A line is checked when it is new or its Item or
  Covered changes, and every line when the claim's unit, Issue Date or override changes; so a save that changes none of
  them (a delivery that closes the claim) is not stopped by coverage that ended later.
- **The override.** The role in Support Settings' Warranty Approver Role (default Maintenance Manager) ticks Coverage
  Override and gives the reason; then any line may be Covered. The fields are at permlevel 1 (`override_rights.py`), and
  the gate asks for the role too. The server writes who and when, and a Comment on the claim and on its Issue
  (`comment_override`, its `on_update` hook): "Covered by override: <reason> - <user>".
- **The order** (`check_order`, a `validate` hook of Sales Order). A line Given Under Warranty must come from a claim
  line that is Covered and allowed (by the coverage or the override), or be an RMA replacement (`rma_item`) whose old
  unit's parts are covered on the order's date (`replacement_covered`, which the RMA's button uses too).
- `line_covered` is what the claim form asks when a line's Item is set, and `covered_items` what Send items asks: whether
  the coverage covers the Item. A new line starts Covered as they say.
"""

import frappe
from frappe import _
from frappe.utils import formatdate, getdate, now_datetime, nowdate

from hub_erp.service import components, coverage, settings, terms
from hub_erp.service.billing_rule import ADD
from hub_erp.service.types.coverage_answer import CoverageAnswer

WARRANTY_CLAIM = "Warranty Claim"
PART = "Warranty Claim Part"
RMA_ITEM = "RMA Item"
ISSUE = "Issue"
# The claim fields that, when they change, mean every line is checked again.
CLAIM_KEYS = ("serial_no", "complaint_date", "coverage_override")


@frappe.whitelist()
def line_covered(serial_no: str | None, item_code: str, on_date: str | None = None) -> int:
	"""Whether the unit's coverage on `on_date` covers the Item: 1 or 0."""
	frappe.has_permission(WARRANTY_CLAIM, "read", throw=True)
	return covered_items(serial_no, [item_code], on_date).get(item_code, 0)


def covered_items(serial_no: str | None, item_codes: list[str], on_date=None) -> dict[str, int]:
	"""Each Item, 1 when the unit's coverage on `on_date` covers it and 0 when not, as a new Covered line starts."""
	answer = coverage.resolve(serial_no, on_date) if serial_no else None
	return {code: int(_covers(answer, part_component(code))) for code in dict.fromkeys(item_codes) if code}


def part_component(item_code: str) -> str | None:
	"""The component that decides a part line: its Item's own, else the default Parts component."""
	return components.component_of(item_code) or terms.default_components().parts


def check_claim(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: the override is the approver's, and each Covered line is covered."""
	approver = settings.approver_role()
	_check_override(doc, approver)
	if doc.get("coverage_override"):
		return
	before = doc.get_doc_before_save()
	everything = before is None or any(_changed(doc, before, field) for field in CLAIM_KEYS)
	old_rows = {row.name: row for row in (before.get("parts") or [])} if before else {}
	answer = coverage.resolve(doc.serial_no, doc.complaint_date) if doc.serial_no else None
	defaults = terms.default_components()
	checks = [
		(field, label, component)
		for field, label, component in (
			("parts_covered", _("Parts Covered"), defaults.parts),
			("labor_covered", _("Labor Covered"), defaults.labor),
		)
		if doc.get(field) and (everything or _changed(doc, before, field))
	]
	for field, label, component in checks:
		if not _covers(answer, component):
			frappe.throw(
				_("{0} is ticked. {1}").format(label, refusal(doc.serial_no, component, answer, approver))
			)
	for row in doc.get("parts") or []:
		if row.action != ADD or not row.covered:
			continue
		old = old_rows.get(row.name)
		if not (everything or old is None or old.item_code != row.item_code or not old.covered):
			continue
		component = part_component(row.item_code)
		if not _covers(answer, component):
			frappe.throw(
				_("Row {0}: {1} is Covered. {2}").format(
					row.idx, row.item_code, refusal(doc.serial_no, component, answer, approver)
				)
			)


def refusal(
	serial_no: str | None, component: str | None, answer: CoverageAnswer | None, approver: str | None
) -> str:
	"""Why a component is not covered, in words, and who can override it (no one, with no `approver`)."""
	if not serial_no:
		why = _("The claim names no Serial No, so no coverage covers it.")
	elif (part := _part(answer, component)) and part.covered_until:
		why = _("{0} coverage of {1} ended on {2}.").format(
			component, serial_no, formatdate(part.covered_until)
		)
	else:
		why = _("{0} has no {1} coverage.").format(serial_no, component or _("Parts"))
	if not approver:
		return why
	return _("{0} Ask a {1} to override.").format(why, _(approver))


def comment_override(doc, method=None) -> None:
	"""The `on_update` hook of Warranty Claim: an override that was just given is said on the claim and on its Issue."""
	if not doc.flags.get("override_given"):
		return
	doc.flags.override_given = False
	note = _("Covered by override: {0} - {1}").format(doc.override_reason.strip(), doc.override_by)
	doc.add_comment("Comment", note)
	if doc.get("issue"):
		frappe.get_doc(ISSUE, doc.issue).add_comment("Comment", note)


def check_order(doc, method=None) -> None:
	"""The `validate` hook of Sales Order: each line Given Under Warranty comes from a claim line that is allowed, or
	from an RMA replacement whose old unit is covered."""
	approver = settings.approver_role()
	for row in doc.get("items") or []:
		if not row.get("given_under_warranty"):
			continue
		if row.get("warranty_claim_part"):
			reason = _claim_line_refusal(row, approver)
		elif row.get("rma_item"):
			reason = _replacement_refusal(row, doc.transaction_date)
		else:
			reason = _("it comes from no Warranty Claim line and no RMA line.")
		if reason:
			frappe.throw(
				_("Row {0}: {1} is Given Under Warranty, but {2}").format(row.idx, row.item_code, reason)
			)


def replacement_covered(serial_no: str | None, on_date=None) -> bool:
	"""Whether an RMA replacement of `serial_no` is free: the old unit's parts are covered on `on_date`."""
	return bool(serial_no and coverage.resolve(serial_no, on_date).parts_covered)


def _check_override(doc, approver: str) -> None:
	"""Only the approver changes the override; a ticked one has a reason, and who gave it and when."""
	before = doc.get_doc_before_save()
	was = bool(before and before.get("coverage_override"))
	ticked = bool(doc.get("coverage_override"))
	reason = (doc.get("override_reason") or "").strip()
	changed = (ticked and (not was or reason != (before.get("override_reason") or "").strip())) or (
		was and not ticked
	)
	if changed and approver not in frappe.get_roles():
		frappe.throw(
			_("Only a {0} can change the Coverage Override.").format(_(approver)), frappe.PermissionError
		)
	if not ticked:
		doc.update({"override_reason": None, "override_by": None, "override_on": None})
		return
	if not reason:
		frappe.throw(
			_("Give the Override Reason: why the lines are Covered when the coverage does not cover them.")
		)
	if changed:
		doc.override_by = frappe.session.user
		doc.override_on = now_datetime()
		doc.flags.override_given = True


def _claim_line_refusal(row, approver: str) -> str | None:
	part = frappe.db.get_value(PART, row.warranty_claim_part, ["parent", "covered"], as_dict=True)
	if not part:
		return _("its Warranty Claim line is gone.")
	if not part.covered:
		return _("its line on {0} is not Covered.").format(part.parent)
	claim = frappe.db.get_value(
		WARRANTY_CLAIM, part.parent, ["serial_no", "complaint_date", "coverage_override"], as_dict=True
	)
	if claim.coverage_override:
		return None
	answer = coverage.resolve(claim.serial_no, claim.complaint_date) if claim.serial_no else None
	component = part_component(row.item_code)
	if _covers(answer, component):
		return None
	return refusal(claim.serial_no, component, answer, approver)


def _replacement_refusal(row, on_date) -> str | None:
	"""Why an RMA replacement line is not free, with no one to ask: an RMA has no override."""
	serial_no = frappe.db.get_value(RMA_ITEM, row.rma_item, "serial_no")
	if not serial_no:
		return _("its RMA line names no Serial No.")
	answer = coverage.resolve(serial_no, on_date)
	if answer.parts_covered:
		return None
	return refusal(serial_no, terms.default_components().parts, answer, None)


def _part(answer: CoverageAnswer | None, component: str | None):
	if answer is None:
		return None
	return next((part for part in answer.named if part.component == component), None)


def _covers(answer: CoverageAnswer | None, component: str | None) -> bool:
	part = _part(answer, component)
	return bool(part and part.covered)


def _changed(doc, before, field: str) -> bool:
	old, new = before.get(field), doc.get(field)
	if field == "complaint_date":
		return getdate(old or nowdate()) != getdate(new or nowdate())
	return (old or None) != (new or None)
