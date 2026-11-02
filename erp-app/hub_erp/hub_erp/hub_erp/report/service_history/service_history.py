# License: MIT
"""The Service History Script Report: the events of one unit (`history.events_for`), newest first, under a line
about the unit and its coverage today."""

import frappe
from frappe import _
from frappe.utils import escape_html

from hub_erp.service import coverage, history

SERIAL_NO = "Serial No"


def execute(filters=None):
	serial_no = (filters or {}).get("serial_no")
	if not serial_no:
		return columns(), [], _("Choose a Serial No.")
	frappe.has_permission(SERIAL_NO, "read", serial_no, throw=True)
	rows = [
		{
			"when": event.when,
			"kind": event.kind,
			"doctype": event.doctype,
			"name": event.name,
			"status": event.status,
			"detail": event.detail,
		}
		for event in history.events_for(serial_no)
	]
	return columns(), rows, summary(serial_no)


def summary(serial_no: str) -> str:
	"""The unit's item, customer and coverage today, as one line."""
	unit = frappe.db.get_value(
		SERIAL_NO, serial_no, ["item_code", "item_name", "customer", "installed_at"], as_dict=True
	)
	answer = coverage.resolve(serial_no)
	none = _("none")
	parts = [
		f"{escape_html(unit.item_code)} {escape_html(unit.item_name or '')}".strip(),
		_("Customer: {0}").format(escape_html(unit.customer or none)),
		_("Installed at: {0}").format(escape_html(unit.installed_at or none)),
		*(_component_line(part, none) for part in answer.components),
	]
	return " · ".join(parts)


def _component_line(part, none: str) -> str:
	name = escape_html(coverage.label(part.component))
	if part.lifetime:
		return _("{0}: lifetime").format(name)
	return _("{0} covered until: {1}").format(name, _format_date(part.covered_until) or none)


def _format_date(day) -> str | None:
	return frappe.format(day, "Date") if day else None


def columns() -> list[dict]:
	return [
		{"fieldname": "when", "label": _("Date"), "fieldtype": "Date", "width": 110},
		{"fieldname": "kind", "label": _("Event"), "fieldtype": "Data", "width": 140},
		{
			"fieldname": "name",
			"label": _("Document"),
			"fieldtype": "Dynamic Link",
			"options": "doctype",
			"width": 180,
		},
		{"fieldname": "doctype", "label": _("Document Type"), "fieldtype": "Data", "width": 140},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 120},
		{"fieldname": "detail", "label": _("Detail"), "fieldtype": "Data", "width": 360},
	]
