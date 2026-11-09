# License: MIT
"""The names Hub Core adds to a condition, one set for every tool that has conditions: an Assignment Rule's Assign
Condition (`service/offer_rules/conditions.py`) and a Workflow transition's Condition (`workflow.py`).

Frappe evaluates a condition with the record as its only data. These read other records, so a rule can say what it
needs without a field added to the DocType:

    value("Item", item_code, "brand") == "Acme"
    is_under("Territory", territory, "West Coast")
    count("Warranty Claim", {"serial_no": serial_no, "creation": [">=", days_ago(90)]}) > 1
    exists("Serial No", {"name": serial_no, "warranty_expiry_date": [">=", days_ago(0)]})

They read the database as the system, not as the user, as Frappe's own `frappe.db.get_value` in a Workflow condition
does. Only a System Manager may write an Assignment Rule or a Workflow, and a condition gives back a number or a
yes/no, never a record. A count limited to what the user may read would give two users two answers for the same
record, so a rule could be skipped by a user who cannot read its records.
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
