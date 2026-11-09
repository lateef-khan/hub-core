# License: MIT
"""The Assign Condition of an "Offer in Turn" rule.

Frappe evaluates a condition with the record's own fields as the only names (`frappe.safe_eval`). An offer rule's
condition also has Hub Core's condition helpers (`conditions/helpers.py`: `value`, `is_under`, `count`, `exists`,
`days_ago`), the same set a Workflow condition has, so it can read what a rule needs of other records, such as the
brand of the visit's model or whether its territory is under another:

    value("Item", item_code, "brand") == "Acme"
    is_under("Territory", territory, "West Coast")

Only a System Manager may write an Assignment Rule, as for Frappe's own conditions.
"""

import frappe

from hub_erp.conditions.helpers import HELPERS


def holds(code: str | None, doc, rule: str, blank: bool) -> bool:
	"""Whether the condition `code` holds for the record `doc` (a dict). `blank`: what a blank condition means. A
	condition that fails to run is logged and counts as not holding, as Frappe's do."""
	if not code:
		return blank

	try:
		return bool(frappe.safe_eval(code, dict(HELPERS), doc))
	except Exception:  # noqa: BLE001 - see the docstring
		frappe.log_error(title=f"The condition of Assignment Rule {rule} could not run")
		return False
