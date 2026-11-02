# License: MIT
"""The Installed Base Script Report: a customer's units (the Serial Nos that name the customer), with where and
when each was installed (`installation.py`) and until when each warranty component covers the unit
(`coverage.resolve_many`)."""

import frappe
from frappe import _

from hub_erp.service import coverage
from hub_erp.service.types.coverage_answer import CoverageAnswer

SERIAL_NO = "Serial No"
UNIT_FIELDS = [
	"name",
	"item_code",
	"item_name",
	"installed_at",
	"installation_date",
	"maintenance_status",
]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.customer:
		return columns(), [], _("Choose a Customer to list their units.")
	where = {"customer": filters.customer}
	if filters.item_code:
		where["item_code"] = filters.item_code
	units = frappe.get_list(
		SERIAL_NO, filters=where, fields=UNIT_FIELDS, order_by="item_code asc, name asc", limit_page_length=0
	)
	answers = coverage.resolve_many([unit.name for unit in units])
	return columns(), [row for unit in units for row in rows_of(unit, answers[unit.name])], None


def rows_of(unit, answer: CoverageAnswer) -> list[dict]:
	"""A row for each component the unit's coverage names, in the order the coverage lists them. A unit with none has one
	row with no component."""
	return [
		{
			"serial_no": unit.name,
			"item_code": unit.item_code,
			"item_name": unit.item_name,
			"installed_at": unit.installed_at,
			"installation_date": unit.installation_date,
			"maintenance_status": unit.maintenance_status,
			"component": coverage.label(part.component) if part else None,
			"covered_until": part.covered_until if part else None,
			"lifetime": int(part.lifetime) if part else 0,
		}
		for part in answer.components or (None,)
	]


def columns() -> list[dict]:
	return [
		{
			"fieldname": "serial_no",
			"label": _("Serial No"),
			"fieldtype": "Link",
			"options": SERIAL_NO,
			"width": 160,
		},
		{
			"fieldname": "item_code",
			"label": _("Item Code"),
			"fieldtype": "Link",
			"options": "Item",
			"width": 140,
		},
		{"fieldname": "item_name", "label": _("Item Name"), "fieldtype": "Data", "width": 200},
		{
			"fieldname": "installed_at",
			"label": _("Installed At"),
			"fieldtype": "Link",
			"options": "Address",
			"width": 200,
		},
		{
			"fieldname": "installation_date",
			"label": _("Installation Date"),
			"fieldtype": "Date",
			"width": 120,
		},
		{"fieldname": "maintenance_status", "label": _("Warranty Status"), "fieldtype": "Data", "width": 130},
		{"fieldname": "component", "label": _("Component"), "fieldtype": "Data", "width": 150},
		{"fieldname": "covered_until", "label": _("Covered Until"), "fieldtype": "Date", "width": 130},
		{"fieldname": "lifetime", "label": _("Lifetime"), "fieldtype": "Check", "width": 80},
	]
