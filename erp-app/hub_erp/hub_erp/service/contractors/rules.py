# License: MIT
"""The "Offer in Turn" Assignment Rules to contractors and the jobs they read, from the site.

`assignment_rule.py` decides which rule a job takes; this reads the enabled rules (Frappe's Assignment Rule with the rule
type "Offer in Turn" and Offer To "Supplier", `service/offer_rules`) and what their conditions need of a visit (Task): the
brand and Item Groups of its model, its territories and its dealer. A rule's Assign Condition, when it has one, must hold
too. `filters_of` is the visit as the Contractor Explorer's filters, so the explorer and the offers rank the same way. Whose
preferred contractors rank first for a visit is `preferred_party`: its own customer when one of that customer's rows holds
for the visit's area, else the dealer of its unit.
"""

import frappe
from frappe.utils import cint, flt

from hub_erp.service.contractors import assignment_rule, explorer, ranking, settings
from hub_erp.service.contractors.ranking import DEFAULT_STEPS, RankingSteps
from hub_erp.service.offer_rules.names import OFFER_IN_TURN, RULE, STEP, SUPPLIER

TASK = "Task"

# The rule's fields the code reads, under the names of `assignment_rule.Rule`.
RULE_FIELDS = {
	"name": "name",
	"priority": "priority",
	"offer_brand": "brand",
	"offer_item_group": "item_group",
	"offer_territory": "territory",
	"offer_needs_dealer": "needs_dealer",
	"offer_by_itself": "auto_assign",
	"offer_preferred": "offer_preferred",
	"offer_others": "offer_others",
	"offer_skill": "offer_skill",
	"offer_reply_days": "reply_days",
	"offer_after_limit": "after_limit",
	"offer_max_offers": "max_offers",
	"offer_person_rule": "person_rule",
}
CONTRACTOR_RULES = {"rule": OFFER_IN_TURN, "offer_party_type": SUPPLIER, "document_type": TASK}


def rule_of(values: dict, step_rows: list[dict] | None = None) -> assignment_rule.Rule:
	"""A rule's row, under the names of `RULE_FIELDS`, and its ranking step rows in their order, as the rule the code
	reads. A blank number keeps the code's default."""
	return assignment_rule.Rule(
		name=values["name"],
		priority=cint(values.get("priority")),
		brand=values.get("brand") or "",
		item_group=values.get("item_group") or "",
		territory=values.get("territory") or "",
		needs_dealer=bool(cint(values.get("needs_dealer"))),
		steps=steps_of(step_rows or []),
		auto_assign=bool(cint(values.get("auto_assign"))),
		offer_preferred=bool(cint(values.get("offer_preferred"))),
		offer_others=bool(cint(values.get("offer_others"))),
		offer_skill=values.get("offer_skill") or "",
		reply_days=flt(values.get("reply_days")) or assignment_rule.DEFAULT_REPLY_DAYS,
		after_limit=values.get("after_limit") or assignment_rule.NEXT_IN_TURN,
		max_offers=cint(values.get("max_offers")) or assignment_rule.DEFAULT_MAX_OFFERS,
		person_rule=values.get("person_rule") or "",
	)


def steps_of(rows: list[dict]) -> RankingSteps:
	"""The ranking steps of a rule's step rows (`step`, `leave_out`, `number`), in their order. A step with no row is off.
	The postal code characters compared are the Area row's number, else the Preferred row's."""
	by_step = {row.get("step"): row for row in rows if row.get("step") in ranking.STEPS}
	area = by_step.get(ranking.AREA) or {}
	price = by_step.get(ranking.PRICE) or {}
	length = (
		area.get("number")
		if ranking.AREA in by_step
		else (by_step.get(ranking.PREFERRED) or {}).get("number")
	)
	return RankingSteps(
		use_preferred=ranking.PREFERRED in by_step,
		use_area=ranking.AREA in by_step,
		area_required=bool(cint(area.get("leave_out"))),
		postal_prefix_length=max(cint(length), 0),
		use_skills=ranking.SKILLS in by_step,
		must_have_required=bool(cint((by_step.get(ranking.SKILLS) or {}).get("leave_out"))),
		use_price=ranking.PRICE in by_step,
		max_estimate=max(flt(price.get("number")), 0.0) if cint(price.get("leave_out")) else 0.0,
		order=tuple(by_step),
	)


def _rules(filters: dict) -> list[assignment_rule.Rule]:
	rows = frappe.get_all(
		RULE,
		filters={**CONTRACTOR_RULES, **filters},
		fields=[f"{field} as {name}" for field, name in RULE_FIELDS.items()],
	)
	steps: dict[str, list[dict]] = {}
	if rows:
		for step in frappe.get_all(
			STEP,
			filters={"parenttype": RULE, "parent": ("in", [row["name"] for row in rows])},
			fields=["parent", "step", "leave_out", "number"],
			order_by="idx asc",
		):
			steps.setdefault(step["parent"], []).append(step)

	return [rule_of(row, steps.get(row["name"])) for row in rows]


def enabled_rules() -> list[assignment_rule.Rule]:
	return _rules({"disabled": 0})


def named_rule(name: str) -> assignment_rule.Rule | None:
	found = _rules({"name": name})
	return found[0] if found else None


def rule_for(visit) -> assignment_rule.Rule | None:
	"""The enabled rule the visit takes, or None: of the rules whose Assign Condition holds for it."""
	rules = [rule for rule in enabled_rules() if condition_holds(rule.name, visit)]
	return assignment_rule.choose(rules, job_of(visit)) if rules else None


def condition_holds(rule: str, visit) -> bool:
	"""The rule's Assign Condition, run as Frappe's rule runs it, with the lookups of an offer rule
	(`offer_rules/conditions.py`). A blank one holds."""
	values = visit.as_dict() if hasattr(visit, "as_dict") else dict(visit)
	return bool(frappe.get_cached_doc(RULE, rule).safe_eval("assign_condition", values))


def steps_for(filters: dict) -> tuple[RankingSteps, str]:
	"""The ranking steps of the explorer's filters, and the rule they come from: the rule picked, else the rule of the
	visit Book visit picks for, else every step on and none leaving anyone out."""
	rule = named_rule(filters["rule"]) if filters.get("rule") else None
	if rule is None and filters.get("task") and frappe.db.exists(TASK, filters["task"]):
		rule = rule_for(frappe.get_doc(TASK, filters["task"]))
	return (rule.steps, rule.name) if rule else (DEFAULT_STEPS, "")


def job_of(visit) -> assignment_rule.Job:
	"""What a rule's conditions read of the visit."""
	item_code = visit.get("item_code")
	brand, item_group, template = (
		frappe.db.get_value("Item", item_code, ["brand", "item_group", "variant_of"]) if item_code else None
	) or ("", "", "")
	if not brand and template:
		brand = frappe.db.get_value("Item", template, "brand") or ""
	return assignment_rule.Job(
		brand=brand or "",
		item_groups=tuple(_chain("Item Group", item_group)),
		territories=tuple(explorer.territory_chain(visit.get("territory") or "")),
		dealer=visit.get("dealer") or "",
	)


def postal_code_of(visit) -> str:
	"""The postal code of the visit's Service Address."""
	address = visit.get("service_address")
	return (frappe.db.get_value("Address", address, "pincode") if address else "") or ""


def preferred_party(visit, postal_code: str) -> str:
	"""The Customer whose Preferred Contractors rank first for the visit: the visit's own customer when one of its rows
	holds for the visit's postal code or territory, else the dealer of the visit's unit (Sold Through), else none."""
	customer = visit.get("customer") or ""
	rows = explorer.preferred_rows(customer)
	if rows:
		rule = rule_for(visit)
		length = (rule.steps if rule else DEFAULT_STEPS).postal_prefix_length
		area = explorer.territory_chain(visit.get("territory") or "")
		if any(ranking.row_holds(row, postal_code, area, length) for row in rows):
			return customer
	return visit.get("dealer") or ""


def filters_of(visit) -> dict:
	"""The visit as the Contractor Explorer's filters: its postal code, territory, model, preferred party (the filter
	`dealer`) and Required Skills."""
	postal_code = postal_code_of(visit)
	return explorer.parse_filters(
		{
			"postal_code": postal_code,
			"territory": visit.get("territory") or "",
			"item_code": visit.get("item_code") or "",
			"dealer": preferred_party(visit, postal_code),
			"task": visit.name,
			"hours": settings.estimate_hours(),
		}
	)


def _chain(doctype: str, name: str | None) -> list[str]:
	"""The record of a tree, then each one above it, nearest first."""
	if not name:
		return []
	lft, rgt = frappe.db.get_value(doctype, name, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return [name]
	return frappe.get_all(
		doctype, filters={"lft": ["<=", lft], "rgt": [">=", rgt]}, order_by="lft desc", pluck="name"
	)
