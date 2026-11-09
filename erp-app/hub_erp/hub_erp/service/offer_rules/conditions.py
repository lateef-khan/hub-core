# License: MIT
"""The Assign Condition of an "Offer in Turn" rule.

Frappe evaluates a condition with the record's own fields as the only names (`frappe.safe_eval`). An offer rule's
condition also has five helpers that read other records, so a rule can say what it needs without a field added to the
DocType, such as the brand of the visit's model or whether its territory is under another:

    value("Item", item_code, "brand") == "Acme"
    is_under("Territory", territory, "West Coast")
    exists("Item", {"name": item_code, "brand": "Acme"})
    count("Task", {"customer": customer, "creation": [">=", days_ago(30)]}) > 2

They read the database as the system, not as the user. Only a System Manager may write an Assignment Rule, as for
Frappe's own conditions, and a helper gives back a value, a number or a yes/no, never a record. A count limited to what
the user may read would give two users two answers for the same record.

A Workflow condition does not get these: it uses Frappe's own `frappe.db.get_value` and `frappe.utils` names
(`docs/workflow-guards.md`).
"""

import frappe
from frappe.utils import add_days, nowdate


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


def count(doctype: str, filters: dict | None = None) -> int:
	"""How many records of the DocType match the filters (Frappe's filter dict)."""
	return frappe.db.count(doctype, filters or {})


def exists(doctype: str, filters: dict | str | None = None) -> bool:
	"""Whether a record of the DocType matches the filters, or has that name."""
	return bool(frappe.db.exists(doctype, filters or {}))


def days_ago(days: int) -> str:
	"""The date `days` days before today, for a filter such as `{"creation": [">=", days_ago(90)]}`."""
	return add_days(nowdate(), -days)


HELPERS = {
	"value": value,
	"is_under": is_under,
	"count": count,
	"exists": exists,
	"days_ago": days_ago,
}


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
