# License: MIT
"""The sources of a unit's service history that ERPNext and this app have today (`history.py`)."""

import frappe
from frappe import _
from frappe.utils import cstr, strip_html

from hub_erp.service.coverage import with_components
from hub_erp.service.terms import default_components
from hub_erp.service.types.history_event import HistoryEvent

SERIAL_NO = "Serial No"
SHORT = 140


def shorten(text: str | None, length: int = SHORT) -> str:
	"""`text` as one plain line, cut at `length` characters with an ellipsis."""
	plain = " ".join(strip_html(cstr(text)).split())
	return plain if len(plain) <= length else plain[: length - 1].rstrip() + "…"


def stock_moves(serial_no: str) -> list[HistoryEvent]:
	"""Each stock movement of the unit: a delivery, a receipt, a return, a transfer."""
	entries = frappe.get_all(
		"Serial and Batch Entry",
		filters={"serial_no": serial_no, "is_cancelled": 0},
		fields=["voucher_type", "voucher_no", "type_of_transaction", "posting_datetime", "warehouse"],
		order_by="posting_datetime asc",
	)
	return [
		HistoryEvent(
			when=entry.posting_datetime,
			kind=_("Stock Out") if entry.type_of_transaction == "Outward" else _("Stock In"),
			doctype=entry.voucher_type,
			name=entry.voucher_no,
			detail=entry.warehouse,
		)
		for entry in entries
		if frappe.has_permission(entry.voucher_type, "read", entry.voucher_no)
	]


def installation(serial_no: str) -> list[HistoryEvent]:
	"""The installation the Serial No records (`installation.py`)."""
	unit = frappe.db.get_value(
		SERIAL_NO, serial_no, ["installation_date", "installation_note", "installed_at"], as_dict=True
	)
	if not unit or not unit.installation_date:
		return []
	linked = unit.installation_note and frappe.has_permission(
		"Installation Note", "read", unit.installation_note
	)
	return [
		HistoryEvent(
			when=unit.installation_date,
			kind=_("Installed"),
			doctype="Installation Note" if linked else None,
			name=unit.installation_note if linked else None,
			detail=unit.installed_at,
		)
	]


def coverage(serial_no: str) -> list[HistoryEvent]:
	"""Each submitted or voided Warranty Coverage of the unit, from its start date: until when it covers parts, labor
	and each other component it names, or for life."""
	if not frappe.has_permission("Warranty Coverage", "read"):
		return []
	rows = frappe.get_list(
		"Warranty Coverage",
		filters={"serial_no": serial_no, "docstatus": ("in", (1, 2))},
		fields=["name", "coverage_item", "start_date", "status"],
		order_by="start_date asc, creation asc",
	)
	defaults = default_components()
	return [
		HistoryEvent(
			when=row.start_date,
			kind=_("Coverage"),
			doctype="Warranty Coverage",
			name=row.name,
			status=row.status,
			detail=_coverage_detail(row, defaults),
		)
		for row in with_components(rows)
	]


def _coverage_detail(row, defaults) -> str:
	by_name = {part.component: part for part in row.components}

	def default(label: str, name: str | None) -> str:
		part = by_name.get(name)
		return _period(label, part.end_date if part else None, bool(part and part.lifetime))

	periods = [
		default(_("parts"), defaults.parts),
		default(_("labor"), defaults.labor),
		*(
			_period(part.component, part.end_date, part.lifetime)
			for part in row.components
			if part.component not in (defaults.parts, defaults.labor)
		),
	]
	return "{}: {}".format(row.coverage_item, ", ".join(periods))


def _period(label: str, end, lifetime) -> str:
	if lifetime:
		return _("{0}: lifetime").format(label)
	return _("{0} until {1}").format(label, frappe.format(end, "Date") if end else _("none"))


def warranty_claims(serial_no: str) -> list[HistoryEvent]:
	"""Each Warranty Claim of the unit that was not cancelled."""
	if not frappe.has_permission("Warranty Claim", "read"):
		return []
	rows = frappe.get_list(
		"Warranty Claim",
		filters={"serial_no": serial_no, "docstatus": ("<", 2)},
		fields=["name", "complaint_date", "status", "complaint"],
		order_by="complaint_date asc, creation asc",
	)
	return [
		HistoryEvent(
			when=row.complaint_date,
			kind=_("Warranty Claim"),
			doctype="Warranty Claim",
			name=row.name,
			status=row.status,
			detail=shorten(row.complaint),
		)
		for row in rows
	]


def rmas(serial_no: str) -> list[HistoryEvent]:
	"""Each RMA that was not cancelled and has a line for the unit: the unit sent back, or the unit sent out to
	replace one (`replacement_serial_no`)."""
	if not frappe.has_permission("RMA", "read"):
		return []
	lines = frappe.get_all(
		"RMA Item",
		filters={"parenttype": "RMA"},
		or_filters={"serial_no": serial_no, "replacement_serial_no": serial_no},
		fields=["parent", "serial_no", "rma_type"],
	)
	if not lines:
		return []
	detail = {}
	for line in lines:
		text = line.rma_type if line.serial_no == serial_no else _("Replaces {0}").format(line.serial_no)
		detail.setdefault(line.parent, text)
	rows = frappe.get_list(
		"RMA",
		filters={"name": ("in", list(detail)), "docstatus": ("<", 2)},
		fields=["name", "posting_date", "status"],
		order_by="posting_date asc, creation asc",
	)
	return [
		HistoryEvent(
			when=row.posting_date,
			kind=_("RMA"),
			doctype="RMA",
			name=row.name,
			status=row.status,
			detail=detail[row.name],
		)
		for row in rows
	]


def visits(serial_no: str) -> list[HistoryEvent]:
	"""Each visit (a Task, `visits.py`) of the unit that was not cancelled, on the day it was done, else the day it was
	planned, else the day it was made. A site that has not migrated yet has no `serial_no` on Task, and this source
	finds nothing."""
	if not (frappe.has_permission("Task", "read") and frappe.get_meta("Task").has_field("serial_no")):
		return []
	rows = frappe.get_list(
		"Task",
		filters={"serial_no": serial_no, "status": ("!=", "Cancelled")},
		fields=[
			"name",
			"subject",
			"status",
			"completion_status",
			"completed_on",
			"exp_start_date",
			"creation",
			"work_done",
		],
		order_by="creation asc",
	)
	return [
		HistoryEvent(
			when=row.completed_on or row.exp_start_date or row.creation,
			kind=_("Visit"),
			doctype="Task",
			name=row.name,
			status=row.completion_status or row.status,
			detail=shorten(row.work_done or row.subject),
		)
		for row in rows
	]


def maintenance_visits(serial_no: str) -> list[HistoryEvent]:
	"""Each Maintenance Visit that names the unit in one of its purposes."""
	if not frappe.has_permission("Maintenance Visit", "read"):
		return []
	work = frappe.get_all(
		"Maintenance Visit Purpose",
		filters={"serial_no": serial_no, "parenttype": "Maintenance Visit"},
		fields=["parent", "work_done"],
	)
	if not work:
		return []
	done = {row.parent: row.work_done for row in work}
	rows = frappe.get_list(
		"Maintenance Visit",
		filters={"name": ("in", list(done)), "docstatus": ("<", 2)},
		fields=["name", "mntc_date", "status", "completion_status"],
		order_by="mntc_date asc, creation asc",
	)
	return [
		HistoryEvent(
			when=row.mntc_date,
			kind=_("Maintenance Visit"),
			doctype="Maintenance Visit",
			name=row.name,
			status=row.completion_status or row.status,
			detail=shorten(done[row.name]),
		)
		for row in rows
	]


def issues(serial_no: str) -> list[HistoryEvent]:
	"""Each Issue that names the unit in its `serial_no` (`custom_fields.py`). A site that has not migrated yet
	has no such field, and this source finds nothing."""
	if not (frappe.has_permission("Issue", "read") and frappe.get_meta("Issue").has_field("serial_no")):
		return []
	rows = frappe.get_list(
		"Issue",
		filters={"serial_no": serial_no},
		fields=["name", "opening_date", "status", "subject"],
		order_by="opening_date asc, creation asc",
	)
	return [
		HistoryEvent(
			when=row.opening_date,
			kind=_("Issue"),
			doctype="Issue",
			name=row.name,
			status=row.status,
			detail=shorten(row.subject),
		)
		for row in rows
	]
