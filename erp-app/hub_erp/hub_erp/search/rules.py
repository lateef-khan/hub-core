# License: MIT
"""The search rules: Hub Core's, for stock and Hub Core DocTypes, and then each company app's (docs/erp-app/search/rules.md).

A company app adds a rule, or replaces one of Hub Core's, with a function under `hub_erp_search_rules` in its hooks.py that
returns its rules. A rule for a DocType that already has one replaces it, so the last installed app's wins. A Link box with no
query of its own uses its DocType's rule, through the search router (`router.py`), whichever app adds the rule.
"""

import frappe

from hub_erp.search.rule import SearchRule
from hub_erp.shared.company_hooks import hook_functions

HOOK = "hub_erp_search_rules"
# Where a request keeps its rules: a Link box asks on every key typed, so the company apps' rules are gathered once.
REQUEST_KEY = "hub_erp_search_rules"

# Each DocType below has an index on its name and on the fields named. Each one found by `words` is in Global Search
# (the ERP's list, and `global_search_doctypes` in hooks.py for RMA and Warranty Claim) and shows its name there.
HUB_CORE_RULES = (
	# A serial is found by the start of its number only. The model and the customer are shown under it (`search_fields`).
	SearchRule("Serial No"),
	# The Customer list's search box asks for two characters at least: its search reads eight DocTypes.
	SearchRule("Customer", fields_prefix=("customer_name",), words=True, min_chars=2),
	SearchRule("Issue", fields_prefix=("customer",), words=True),
	SearchRule("Warranty Claim", fields_prefix=("customer", "serial_no"), words=True),
	SearchRule("RMA", fields_prefix=("customer",), words=True),
	SearchRule("Sales Order", fields_prefix=("customer",), words=True),
	SearchRule("Delivery Note", fields_prefix=("customer",), words=True),
	SearchRule("Sales Invoice", fields_prefix=("customer",), words=True),
	# An Item, by its code or its name, the middle of a word too, through the ERP's Item Search Index (Global Defaults,
	# turned on by `indexes.py`). When the index cannot answer (not built yet, or a text that 25,000 Items hold), the Item
	# table is read for the page only. The rule needs three characters. The index leaves out templates and disabled Items,
	# so they are found by their code from its start.
	SearchRule(
		"Item",
		number=False,
		index="erpnext.stock.doctype.item.item_search.get_item_search_candidates",
		index_fields=("name", "item_name"),
		unindexed=(("has_variants", 1), ("disabled", 1)),
		min_chars=3,
	),
	# A coverage, by its number or the start of its serial. Its customer and coverage item are shown under it, not
	# searched: the middle of a serial or a customer is no index's.
	SearchRule("Warranty Coverage", fields_prefix=("serial_no",)),
	# A visit, by its number, its unit, its customer or its claim, and by its customer's name through the Customer rule.
	SearchRule(
		"Task",
		fields_prefix=("serial_no", "customer", "warranty_claim"),
		words=True,
		linked=(("customer", "Customer"),),
	),
)


def rules() -> dict[str, SearchRule]:
	"""Every rule, by DocType: Hub Core's, then each company app's, in install order. Gathered once a request."""
	found = getattr(frappe.local, REQUEST_KEY, None)
	if found is None:
		found = {rule.doctype: rule for rule in HUB_CORE_RULES}
		for function in hook_functions(HOOK):
			found.update({rule.doctype: rule for rule in function()})

		setattr(frappe.local, REQUEST_KEY, found)

	return found


def rule_of(doctype: str) -> SearchRule | None:
	"""The rule of `doctype`, or None when it has none."""
	return rules().get(doctype)
