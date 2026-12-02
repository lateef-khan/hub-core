# License: MIT
"""The warranty gate: a line is free under the warranty only when the unit's coverage covers it, or when an approver
says so with a reason.

- **The claim** (`check_claim`, a `validate` hook of Warranty Claim). An Add line ticked Covered must be covered by the
  coverage on the claim's Issue Date: by its Item's Warranty Component (`components.component_for`: the component that
  lists the Item, else Support Settings' Component for unlisted parts), or by a whole-unit coverage. With no such
  component the line is not covered. Else the save is refused with the reason in words. A line is checked when it is new
  or its Item, Action or Covered changes, and every line when the claim's unit, Issue Date or override changes; so a save
  that changes none of them (a delivery that closes the claim) is not stopped by coverage that ended later.
- **The override.** The role in Support Settings' Warranty Approver Role (empty: the `warranty_approver` row of
  `access/choices.py`, default Maintenance Manager) ticks Coverage Override and gives the reason. It covers the lines that are Covered when the approver saves the claim (each gets
  Override Covered, which only the server sets). It does not make the visit time free (`labor_covered`). A line
  that another person ticks or adds later, or whose Qty another person raises, is checked as above, and so is every one
  when another person changes the claim's unit or Issue Date; the approver covers them by saving again. The fields are at
  permlevel 1 (`override_rights.py`), and the gate asks for the role too. The server writes who and when, and a Comment on the claim and on its Issue
  (`comment_override`, its `on_update` hook): "Covered by override: <reason> - <user>".
- **The order** (`check_order`, a `validate` hook of Sales Order). A line Given Under Warranty must come from a claim
  line that is Covered and allowed (by the coverage, or Override Covered on a claim with the override), or be an RMA
  replacement whose old unit is covered on the order's date (`replacement_covered`: Support Settings' Component for free
  replacement covers it, or with that blank any component does; the RMA's button uses it too). The RMA line is the order line's `rma_item`, else the RMA Item whose `sales_order_item` is the order line (an
  order made before `rma_item` was).
- **After submit** (`check_raised_free_line`, the `before_update_after_submit` hook of Sales Order Item). When the
  order's Workflow has "Submit only through the Workflow" ticked (`workflow_guards/`), the order was approved before it
  was submitted, so the ERP's Update Items may not raise the stock quantity (Qty times Conversion Factor, so a bigger
  UOM counts too) of a line Given Under Warranty; only the Warranty Approver Role may. A submitted order cannot go back
  to the approval state, so this is the approval again. The check is on the line: Update Items saves each line before
  it saves the order, so the order's own hooks no longer see the old quantity. A free line cannot be added after
  submit: Update Items copies only the Item's own fields onto a new line, and the framework refuses a new line in any other
  save of a submitted order. `check_order` does not run on Update Items.
- `line_covered` is what the claim form asks when a line's Item is set, and `covered_items` what Send items asks: whether
  the coverage covers the Item. A new line starts Covered as they say.
- `labor_covered(claim)` says whether the visit time of a claim is free: the Labor Item of Support Settings is covered by
  its component on the claim's Issue Date (the same rule as for a line). The override does not change it; a person
  unticks Billable on the Timesheet's time rows to give more time free.
"""

import frappe
from frappe import _
from frappe.model.workflow import get_workflow
from frappe.utils import flt, formatdate, getdate, now_datetime, nowdate

from hub_erp.service import components, coverage, rule, settings
from hub_erp.service.billing_rule import ADD
from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.workflow_guards.custom_fields import SUBMIT_ONLY_THROUGH_WORKFLOW

WARRANTY_CLAIM = "Warranty Claim"
PART = "Warranty Claim Part"
RMA_ITEM = "RMA Item"
ISSUE = "Issue"
# The claim fields that, when they change, mean every line is checked again.
UNIT_KEYS = ("serial_no", "complaint_date")
CLAIM_KEYS = (*UNIT_KEYS, "coverage_override")


@frappe.whitelist()
def line_covered(serial_no: str | None, item_code: str, on_date: str | None = None) -> int:
	"""Whether the unit's coverage on `on_date` covers the Item: 1 or 0."""
	frappe.has_permission(WARRANTY_CLAIM, "read", throw=True)
	return covered_items(serial_no, [item_code], on_date).get(item_code, 0)


def covered_items(serial_no: str | None, item_codes: list[str], on_date=None) -> dict[str, int]:
	"""Each Item, 1 when the unit's coverage on `on_date` covers it and 0 when not, as a new Covered line starts."""
	answer = coverage.resolve(serial_no, on_date) if serial_no else None
	return {
		code: int(_covers(answer, components.component_for(code)))
		for code in dict.fromkeys(item_codes)
		if code
	}


def labor_covered(claim: str) -> bool:
	"""Whether the visit time of a Warranty Claim is free: its Labor Item is covered on the claim's Issue Date, by the
	same rule as a part line. The approver's override does not change it. No Labor Item in Support Settings: not free."""
	serial_no, day = frappe.db.get_value(WARRANTY_CLAIM, claim, ["serial_no", "complaint_date"])
	labor_item = frappe.db.get_single_value(settings.SUPPORT_SETTINGS, "labor_item")
	if not (serial_no and labor_item):
		return False
	return _covers(coverage.resolve(serial_no, day), components.component_for(labor_item))


def check_claim(doc, method=None) -> None:
	"""The `validate` hook of Warranty Claim: the override is the approver's and covers the lines Covered at the
	approver's save, and each other Covered line is covered."""
	approver = settings.approver_role()
	_check_override(doc, approver)

	overriding = bool(doc.get("coverage_override"))
	rows = doc.get("parts") or []
	if overriding and approver in frappe.get_roles():
		_cover_by_override(rows)
		return

	before = doc.get_doc_before_save()
	everything = before is None or any(_changed(doc, before, field) for field in CLAIM_KEYS)
	held = overriding and not any(_changed(doc, before, field) for field in UNIT_KEYS)
	old_rows = _rows_by_name(before)
	for row in rows:
		row.override_covered = int(held and _keeps_override(row, old_rows.get(row.name)))

	answer = coverage.resolve(doc.serial_no, doc.complaint_date) if doc.serial_no else None
	for row in rows:
		if not _to_check(row, old_rows.get(row.name), everything):
			continue

		component = components.component_for(row.item_code)
		if not _covers(answer, component):
			frappe.throw(
				_("Row {0}: {1} is Covered. {2}").format(
					row.idx, row.item_code, refusal(doc.serial_no, component, answer, approver)
				)
			)


def _cover_by_override(rows: list) -> None:
	"""The approver's save: the override covers each Covered Add line."""
	for row in rows:
		row.override_covered = int(row.action == ADD and bool(row.covered))


def _rows_by_name(before) -> dict:
	"""The claim's Parts rows before this save, by name. Empty before the first save."""
	return {row.name: row for row in (before.get("parts") or [])} if before else {}


def _keeps_override(row, old) -> bool:
	"""Whether a Covered Add line stays covered by the override: it was covered by it, keeps its Item, and its Qty did
	not go up."""
	return bool(
		row.action == ADD
		and row.covered
		and old
		and old.get("override_covered")
		and old.item_code == row.item_code
		and (row.qty or 0) <= (old.qty or 0)
	)


def _to_check(row, old, everything: bool) -> bool:
	"""Whether a line's coverage is checked on this save: a Covered Add line the override does not cover, when every line
	is checked, or when it is new or its Item, Action or Covered changed."""
	if row.action != ADD or not row.covered or row.override_covered:
		return False

	return bool(
		everything
		or old is None
		or old.item_code != row.item_code
		or old.action != ADD
		or not old.covered
		or old.get("override_covered")
	)


def refusal(
	serial_no: str | None, component: str | None, answer: CoverageAnswer | None, approver: str | None
) -> str:
	"""Why a component is not covered, in words, and who can override it (no one, with no `approver`)."""
	if not serial_no:
		why = _("The claim names no Serial No, so no coverage covers it.")
	elif component is None:
		why = _(
			"No Warranty Component covers this Item. Set the Component for Unlisted Parts in Support Settings."
		)
	elif (part := _part(answer, component)) and part.covered_until:
		why = _("{0} coverage of {1} ended on {2}.").format(
			component, serial_no, formatdate(part.covered_until)
		)
	else:
		why = _("{0} has no {1} coverage.").format(serial_no, component)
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
		elif rma_item := row.get("rma_item") or _replacement_line(row):
			reason = _replacement_refusal(rma_item, doc.transaction_date)
		else:
			reason = _("it comes from no Warranty Claim line and no RMA line.")
		if reason:
			frappe.throw(
				_("Row {0}: {1} is Given Under Warranty, but {2}").format(row.idx, row.item_code, reason)
			)


def check_raised_free_line(row, method=None) -> None:
	"""The `before_update_after_submit` hook of Sales Order Item: a free line's stock quantity (Qty times Conversion
	Factor) raised on an approved, submitted order needs the Warranty Approver Role."""
	if not row.get("given_under_warranty") or not _approved_before_submit(row.parenttype):
		return

	before = row.get_doc_before_save()
	if not before or _stock_qty(row) <= _stock_qty(before):
		return

	approver = settings.approver_role()
	if approver not in frappe.get_roles():
		frappe.throw(
			_(
				"Row {0}: {1} is Given Under Warranty. Only {2} may raise its quantity after the order is approved."
			).format(row.idx, row.item_code, approver)
		)


def _stock_qty(row) -> float:
	"""The line's quantity in the Item's stock unit: Update Items may change the unit as well as the Qty."""
	return flt(row.qty) * (flt(row.conversion_factor) or 1)


def _approved_before_submit(doctype: str) -> bool:
	"""Whether the DocType's active Workflow holds every Submit to its transitions."""
	return bool(frappe.get_meta(doctype).get_workflow()) and bool(
		get_workflow(doctype).get(SUBMIT_ONLY_THROUGH_WORKFLOW)
	)


def replacement_covered(serial_no: str | None, on_date=None) -> bool:
	"""Whether an RMA replacement of `serial_no` is free on `on_date`: Support Settings' Component for free replacement
	covers the old unit, or, with that blank, any component does."""
	if not serial_no:
		return False
	answer = coverage.resolve(serial_no, on_date)
	component = settings.free_replacement_component()
	return _covers(answer, component) if component else answer.any_covered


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
	part = frappe.db.get_value(
		PART, row.warranty_claim_part, ["parent", "covered", "override_covered"], as_dict=True
	)
	if not part:
		return _("its Warranty Claim line is gone.")
	if not part.covered:
		return _("its line on {0} is not Covered.").format(part.parent)
	claim = frappe.db.get_value(
		WARRANTY_CLAIM, part.parent, ["serial_no", "complaint_date", "coverage_override"], as_dict=True
	)
	if claim.coverage_override and part.override_covered:
		return None
	answer = coverage.resolve(claim.serial_no, claim.complaint_date) if claim.serial_no else None
	component = components.component_for(row.item_code)
	if _covers(answer, component):
		return None
	return refusal(claim.serial_no, component, answer, approver)


def _replacement_line(row) -> str | None:
	"""The RMA Item that made the order line, for an order made before the line kept its `rma_item`."""
	if not row.get("name"):
		return None
	return frappe.db.get_value(RMA_ITEM, {"sales_order_item": row.name}, "name")


def _replacement_refusal(rma_item: str, on_date) -> str | None:
	"""Why an RMA replacement line is not free, with no one to ask: an RMA has no override."""
	serial_no = frappe.db.get_value(RMA_ITEM, rma_item, "serial_no")
	if not serial_no:
		return _("its RMA line names no Serial No.")
	if replacement_covered(serial_no, on_date):
		return None
	component = settings.free_replacement_component()
	if component is None:
		return _("{0} has no coverage.").format(serial_no)
	return refusal(serial_no, component, coverage.resolve(serial_no, on_date), None)


def _part(answer: CoverageAnswer | None, component: str | None):
	if answer is None:
		return None
	return next((part for part in answer.components if part.component == component), None)


def _covers(answer: CoverageAnswer | None, component: str | None) -> bool:
	return bool(answer and rule.covers(answer, component))


def _changed(doc, before, field: str) -> bool:
	old, new = before.get(field), doc.get(field)
	if field == "complaint_date":
		return getdate(old or nowdate()) != getdate(new or nowdate())
	return (old or None) != (new or None)
