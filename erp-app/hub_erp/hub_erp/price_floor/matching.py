# License: MIT
"""The Pricing Rules with a Floor Price List that match a line, found with ERPNext's own matching.

ERPNext applies one Pricing Rule to a line, the one with the highest priority, unless every matching rule has Apply
Multiple Pricing Rules. A floor rule is not meant to win: it leaves the price alone (Validate Applied Rule) and sits
beside an ordinary discount rule. So the rule ERPNext records on the line is not always the floor rule, and reading
`pricing_rules` of the line would miss it. Instead this asks ERPNext's matching for every rule the line fits, as
`get_pricing_rules` does before it picks one: the same SQL (item, group or brand, customer, group, territory, company,
dates, price list, warehouse, selling), the rule's own Condition, and its quantity and amount limits. It keeps the
rules with a floor. That gives the same answer whether the discount rule has a priority, Apply Multiple Pricing Rules,
or Ignore Pricing Rule is ticked on the order.

`_get_pricing_rules` is ERPNext's own and has no public name; the pin of ERPNext's version (the ops kit) and the live
test (`test_live_price_floor.py`) are what catch a change to it.
"""

import frappe
from erpnext.accounts.doctype.pricing_rule import utils as pricing_rule_utils
from erpnext.accounts.doctype.pricing_rule.pricing_rule import update_args_for_pricing_rule

from hub_erp.price_floor.line_context import line_context

PRICING_RULE = "Pricing Rule"
APPLY_ON = ("Item Code", "Item Group", "Brand")


def has_floor_rules() -> bool:
	"""Whether any Pricing Rule in use has a floor: the one query that lets a site without them skip the check."""
	return bool(frappe.db.exists(PRICING_RULE, {"disable": 0, "floor_price_list": ["is", "set"]}))


def floor_rules(doc, row) -> list[dict]:
	"""The rows of every enabled Pricing Rule with a floor that matches `row` of `doc`, as ERPNext reads them."""
	context = line_context(doc, row)
	update_args_for_pricing_rule(context)

	values: dict = {}
	candidates = []
	for apply_on in APPLY_ON:
		candidates.extend(pricing_rule_utils._get_pricing_rules(apply_on, context, values))

	candidates = [candidate for candidate in candidates if candidate.get("floor_price_list")]
	candidates = pricing_rule_utils.filter_pricing_rule_based_on_condition(candidates, doc)

	matched = {}
	for candidate in candidates:
		# One rule at a time: ERPNext's own choice between rules is the thing this avoids.
		kept = pricing_rule_utils.filter_pricing_rules(context, [candidate], doc)
		if kept and not kept.get("suggestion"):
			matched[kept["name"]] = kept

	return list(matched.values())
