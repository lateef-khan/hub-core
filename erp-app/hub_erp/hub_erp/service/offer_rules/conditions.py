# License: MIT
"""The Assign Condition of an "Offer in Turn" rule.

The framework evaluates a condition with the record's own fields as the only names (`frappe.safe_eval`). An offer rule's
condition also has two lookups, so it can read what a rule needs of other records, such as the brand of the visit's
model or whether its territory is under another:

    value("Item", item_code, "brand") == "Acme"
    is_under("Territory", territory, "West Coast")

Only a System Manager may write an Assignment Rule, as for the framework's own conditions.
"""

import frappe


def value(doctype: str, name: str | None, fieldname: str):
	"""A field of another record, or None when there is no such record."""
	if not name:
		return None

	return frappe.db.get_value(doctype, name, fieldname)


def is_under(doctype: str, name: str | None, ancestor: str | None) -> bool:
	"""Whether the record of a tree is `ancestor` or under it."""
	if not name or not ancestor:
		return False
	if name == ancestor:
		return True

	inner = frappe.db.get_value(doctype, name, ["lft", "rgt"])
	outer = frappe.db.get_value(doctype, ancestor, ["lft", "rgt"])
	if not inner or not outer:
		return False

	return outer[0] < inner[0] and inner[1] < outer[1]


def holds(code: str | None, doc, rule: str, blank: bool) -> bool:
	"""Whether the condition `code` holds for the record `doc` (a dict). `blank`: what a blank condition means. A
	condition that fails to run is logged and counts as not holding, as the framework's do."""
	if not code:
		return blank

	try:
		return bool(frappe.safe_eval(code, {"value": value, "is_under": is_under}, doc))
	except Exception:  # noqa: BLE001 - see the docstring
		frappe.log_error(title=f"The condition of Assignment Rule {rule} could not run")
		return False
