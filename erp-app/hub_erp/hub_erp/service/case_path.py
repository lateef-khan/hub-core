# License: MIT
"""The Case path bar: where a form's record stands in its case, and the one step that is next.

`case_path(doctype, name)` is the call behind the bar that the Issue, Warranty Claim, Sales Order, Delivery Note and visit
Task forms show (`public/js/case_path.js`). The case is a chain of records: the Issue, the Warranty Claim made from it, the
Sales Order that bills the claim's items, the shipment that sends them and the visits of the claim. Every record names the
one before it (`issue`, `warranty_claim`), so the chain is found from any of them. The rule that sets the states is
`case_path_rule.py`.

Every part is read with the caller's own rights. A step whose records the caller may not read comes back `hidden`, so the bar
does not call it a step to do. A record that is in no claim's chain, such as an ordinary Sales Order, has no path.
"""

from dataclasses import asdict, replace

import frappe
from frappe import _

from hub_erp.service import billing, case_path_rule
from hub_erp.service import billing_rule as rule
from hub_erp.service.types.case_facts import CaseFacts, Visit

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SALES_ORDER = "Sales Order"
QUOTATION = "Quotation"
DELIVERY_NOTE = "Delivery Note"
TASK = "Task"
CANCELLED = "Cancelled"
CLOSED = "Closed"
COMPLETED = "Completed"

CHAIN = (ISSUE, WARRANTY_CLAIM, SALES_ORDER, DELIVERY_NOTE, TASK)
# The doctype that each step's records are of, for the right to read them. The Shipped step's depends on the shipment.
STEP_DOCTYPE = {
	case_path_rule.CASE: ISSUE,
	case_path_rule.ORDER: SALES_ORDER,
	case_path_rule.VISIT: TASK,
}


@frappe.whitelist()
def case_path(doctype: str, name: str) -> dict | None:
	"""The path of the case that the record is in: `claim`, `issue` (the case the claim serves, or None), `claim_position` and
	`claim_count` (which try the claim is among the Issue's claims that are not Cancelled, and how many there are; both None
	with one try), `next` (the key of the step to do, or None) and `steps`, each with `key`, `state`, `doctype`, `name`,
	`action` and `this` (the step is this very record). None when the record is in no claim's chain, or the caller may not read
	that claim."""
	if doctype not in CHAIN:
		frappe.throw(_("{0} has no case path.").format(_(doctype)))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	claim_name = _claim_of(doctype, name)
	if not claim_name or not frappe.has_permission(WARRANTY_CLAIM, "read", doc=claim_name):
		return None
	facts = _facts(frappe.get_doc(WARRANTY_CLAIM, claim_name))
	if doctype == DELIVERY_NOTE:
		# A note that is not submitted has shipped no part row yet, so it is the shipment the bar shows.
		facts = replace(facts, shipment=(DELIVERY_NOTE, name))
	steps = case_path_rule.steps(facts)
	position, count = case_path_rule.claim_try(facts) or (None, None)
	return {
		"claim": claim_name,
		"issue": facts.issue,
		"claim_position": position,
		"claim_count": count,
		"next": next((step.key for step in steps if step.state == "next"), None),
		"steps": [{**asdict(step), "this": (step.doctype, step.name) == (doctype, name)} for step in steps],
	}


def _claim_of(doctype: str, name: str) -> str | None:
	"""The Warranty Claim whose chain the record is in: the Issue's newest claim that is not Cancelled, the claim a Sales Order
	bills, the one of the order a Delivery Note ships, or the one a visit serves."""
	if doctype == WARRANTY_CLAIM:
		return name
	if doctype == ISSUE:
		claims = frappe.get_all(
			WARRANTY_CLAIM,
			filters={"issue": name, "status": ("!=", CANCELLED)},
			order_by="creation desc",
			limit=1,
			pluck="name",
		)
		return claims[0] if claims else None
	if doctype == SALES_ORDER:
		return frappe.db.get_value(SALES_ORDER, name, "warranty_claim")
	if doctype == TASK:
		return frappe.db.get_value(TASK, name, "warranty_claim")
	orders = frappe.get_all(
		f"{DELIVERY_NOTE} Item",
		filters={"parent": name, "against_sales_order": ("is", "set")},
		pluck="against_sales_order",
		parent_doctype=DELIVERY_NOTE,
	)
	return frappe.db.get_value(SALES_ORDER, orders[0], "warranty_claim") if orders else None


def _facts(claim) -> CaseFacts:
	rows = claim.get("parts") or []
	order = claim.get("sales_order")
	quotation = billing.quotation_to_order(claim)
	shipped_rows = [part for part in rows if part.get("delivery_name")]
	shipment = (shipped_rows[-1].delivery_doctype, shipped_rows[-1].delivery_name) if shipped_rows else None
	visits = tuple(
		Visit(visit.name, visit.status == COMPLETED)
		for visit in frappe.get_all(
			TASK,
			filters={"warranty_claim": claim.name, "status": ("!=", CANCELLED)},
			fields=["name", "status"],
			order_by="creation asc",
		)
	)
	issue = claim.get("issue")
	return CaseFacts(
		claim=claim.name,
		closed=claim.status in (CLOSED, CANCELLED),
		issue=issue,
		items=sum(1 for part in rows if part.action == rule.ADD),
		to_order=billing.to_order_count(claim),
		quotation=quotation,
		quotation_submitted=bool(quotation) and frappe.db.get_value(QUOTATION, quotation, "docstatus") == 1,
		order=order,
		order_submitted=bool(order) and frappe.db.get_value(SALES_ORDER, order, "docstatus") == 1,
		shipment=shipment,
		shipped=billing.parts_done(claim),
		visits=visits,
		tries=_tries(issue),
		hidden=_hidden(shipment),
	)


def _tries(issue: str | None) -> tuple[str, ...]:
	"""The claims of the Issue that are not Cancelled, oldest first. `get_list` leaves out a claim the caller may not read."""
	if not issue:
		return ()

	return tuple(
		frappe.get_list(
			WARRANTY_CLAIM,
			filters={"issue": issue, "status": ("!=", CANCELLED)},
			order_by="creation asc, name asc",
			pluck="name",
		)
	)


def _hidden(shipment: tuple[str, str] | None) -> frozenset[str]:
	"""The steps whose records the caller may not read. A shipment is a Delivery Note, or a Sales Invoice that moved stock."""
	needed = {**STEP_DOCTYPE, case_path_rule.SHIPPED: shipment[0] if shipment else DELIVERY_NOTE}
	return frozenset(key for key, doctype in needed.items() if not frappe.has_permission(doctype, "read"))
