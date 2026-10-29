# License: MIT
"""The Contractor Assignment Rules and the jobs they read, from the site.

`assignment_rule.py` decides which rule a job takes; this reads the enabled rules and what their conditions need of a
visit (Task): the brand and Item Groups of its model, its territories and its dealer. `filters_of` is the visit as the
Contractor Explorer's filters, so the explorer and the offers rank the same way. Whose preferred contractors rank first
for a visit is `preferred_party`: its own customer when one of that customer's rows holds for the visit's area, else the
dealer of its unit.
"""

import frappe
from frappe.utils import cint, flt

from hub_erp.service.contractors import assignment_rule, explorer, ranking, settings
from hub_erp.service.contractors.ranking import DEFAULT_STEPS, RankingSteps

RULE = "Contractor Assignment Rule"
TASK = "Task"

STEP_FIELDS = (
	"use_preferred",
	"use_area",
	"area_required",
	"postal_prefix_length",
	"use_skills",
	"must_have_required",
	"use_price",
	"max_estimate",
)
RULE_FIELDS = (
	"name",
	"priority",
	"brand",
	"item_group",
	"territory",
	"needs_dealer",
	"auto_assign",
	"offer_preferred",
	"offer_others",
	"offer_skill",
	"reply_days",
	"after_limit",
	"max_offers",
	*STEP_FIELDS,
)


def rule_of(values: dict) -> assignment_rule.Rule:
	"""A rule's row as the rule the code reads. A blank number keeps the code's default."""
	return assignment_rule.Rule(
		name=values["name"],
		priority=cint(values.get("priority")),
		brand=values.get("brand") or "",
		item_group=values.get("item_group") or "",
		territory=values.get("territory") or "",
		needs_dealer=bool(cint(values.get("needs_dealer"))),
		steps=RankingSteps(
			use_preferred=bool(cint(values.get("use_preferred"))),
			use_area=bool(cint(values.get("use_area"))),
			area_required=bool(cint(values.get("area_required"))),
			postal_prefix_length=max(cint(values.get("postal_prefix_length")), 0),
			use_skills=bool(cint(values.get("use_skills"))),
			must_have_required=bool(cint(values.get("must_have_required"))),
			use_price=bool(cint(values.get("use_price"))),
			max_estimate=max(flt(values.get("max_estimate")), 0.0),
		),
		auto_assign=bool(cint(values.get("auto_assign"))),
		offer_preferred=bool(cint(values.get("offer_preferred"))),
		offer_others=bool(cint(values.get("offer_others"))),
		offer_skill=values.get("offer_skill") or "",
		reply_days=flt(values.get("reply_days")) or assignment_rule.DEFAULT_REPLY_DAYS,
		after_limit=values.get("after_limit") or assignment_rule.NEXT_CONTRACTOR,
		max_offers=cint(values.get("max_offers")) or assignment_rule.DEFAULT_MAX_OFFERS,
	)


def enabled_rules() -> list[assignment_rule.Rule]:
	return [rule_of(row) for row in frappe.get_all(RULE, filters={"enabled": 1}, fields=list(RULE_FIELDS))]


def named_rule(name: str) -> assignment_rule.Rule | None:
	values = frappe.db.get_value(RULE, name, list(RULE_FIELDS), as_dict=True)
	return rule_of(values) if values else None


def rule_for(visit) -> assignment_rule.Rule | None:
	"""The enabled rule the visit takes, or None."""
	rules = enabled_rules()
	return assignment_rule.choose(rules, job_of(visit)) if rules else None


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
