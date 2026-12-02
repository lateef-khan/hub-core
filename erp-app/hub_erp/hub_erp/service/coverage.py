# License: MIT
"""The coverage of a unit: who is covered, and until when.

Coverage is its own record, a submitted Warranty Coverage (`doctype/warranty_coverage/`), because the dates
on a Serial No do not last: the ERP erases them on any return and starts them again on a second delivery.
So the Serial No's `warranty_expiry_date`, `maintenance_status` and `customer` are only a copy, written
back by `restamp` after every coverage change and every stock movement of the serial (`stock.py`), and
once a day (`restamp_all`). The ERP's Warranty Claim, which reads those fields, then keeps working.

A company app uses these functions:

- `resolve(serial_no, on_date)`: what the coverage says on a day, for each component the coverage names (`terms.py`).
  Every screen asks this one rule. `label(component)` is a component's name on a screen ("Whole unit" for none).
- `register(...)`: makes a coverage, such as an extended warranty read from an invoice in another system.
- `move(...)`: takes the coverage of a unit over to the unit that replaces it.
- `transfer(...)`: takes the coverage of a unit over to the unit's new owner.

`view(answer)` is what the coverage screens draw of an answer: a short status and a row per component.

A unit is "managed" once it has had a coverage that was submitted or voided. Only a managed unit is
restamped, so a unit delivered before this app was installed keeps the dates the ERP wrote.
"""

from datetime import date
from types import SimpleNamespace

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from hub_erp.service import rule
from hub_erp.service.types.component_end import ComponentEnd
from hub_erp.service.types.coverage_answer import CoverageAnswer

WARRANTY_COVERAGE = "Warranty Coverage"
COMPONENT = "Warranty Coverage Component"
SERIAL_NO = "Serial No"
ROW_FIELDS = [
	"name",
	"docstatus",
	"serial_no",
	"coverage_item",
	"use",
	"customer",
	"start_date",
	"source_doctype",
	"source_name",
	"source_detail",
]
COMPONENT_FIELDS = ["parent", "component", "end_date", "lifetime"]
SERIAL_FIELDS = [
	"name",
	"warehouse",
	"warranty_expiry_date",
	"amc_expiry_date",
	"maintenance_status",
	"customer",
]
CHUNK = 2000


def label(component: str | None) -> str:
	"""A component's name for a screen: a coverage row with no component covers the whole unit."""
	return component or _("Whole unit")


def item_values(item_code: str):
	"""The Item fields the coverage terms come from."""
	return frappe.get_cached_value("Item", item_code, rule.ITEM_FIELDS, as_dict=True)


def standard_start(serial_no: str) -> date | None:
	"""The start date of the unit's own warranty, which a plan's terms count from. None: it has none."""
	item_code = frappe.db.get_value(SERIAL_NO, serial_no, "item_code")
	return frappe.db.get_value(
		WARRANTY_COVERAGE,
		{"serial_no": serial_no, "coverage_item": item_code, "docstatus": 1},
		"start_date",
		order_by="start_date desc",
	)


def resolve(serial_no: str, on_date: date | str | None = None) -> CoverageAnswer:
	"""What the submitted coverage of `serial_no` says on `on_date` (default: today)."""
	return rule.answer(_rows(serial_no, (1,)), getdate(on_date or nowdate()))


def resolve_many(serial_nos: list[str], on_date: date | str | None = None) -> dict[str, CoverageAnswer]:
	"""`resolve` for many units at once, in a few queries: a screen that lists units asks this."""
	day = getdate(on_date or nowdate())
	rows: dict[str, list] = {}
	for start in range(0, len(serial_nos), CHUNK):
		for row in frappe.get_all(
			WARRANTY_COVERAGE,
			filters={"serial_no": ("in", serial_nos[start : start + CHUNK]), "docstatus": 1},
			fields=ROW_FIELDS,
			order_by="creation asc",
		):
			rows.setdefault(row.serial_no, []).append(row)
	with_components([row for unit in rows.values() for row in unit])
	return {serial_no: rule.answer(rows.get(serial_no, []), day) for serial_no in serial_nos}


def view(answer: CoverageAnswer) -> dict:
	"""What the coverage screens show of an answer (`rule.view_of`), as the browser's shared renderer
	(`hub_erp.service.coverage_view_html`) reads it: `status`, `covered`, `total` and `rows`, one per component (`component_rows`).

	Each row's `days_left` counts from today, whatever day the status is for, to its covered-until day, that day
	counted: 1 on the last day. None when covered for life, or when today is past that day."""
	shown = rule.view_of(answer)
	today = getdate(nowdate())
	return {
		"status": shown.status,
		"covered": shown.covered,
		"total": shown.total,
		"rows": [
			{**row, "days_left": _days_left(part, today)}
			for row, part in zip(component_rows(shown.rows), shown.rows, strict=True)
		],
	}


def _days_left(part, today: date) -> int | None:
	if part.covered_until is None or part.covered_until < today:
		return None

	return (part.covered_until - today).days + 1


def component_rows(components) -> list[dict]:
	"""A row for each component of an answer, for the browser: `component` (its name on a screen), `covered_until` (an
	ISO date, or None for life or none), `covered` and `lifetime` (0 or 1). In the order given: none comes first."""
	return [
		{
			"component": label(row.component),
			"covered_until": row.covered_until.isoformat() if row.covered_until else None,
			"covered": int(row.covered),
			"lifetime": int(row.lifetime),
		}
		for row in components
	]


@frappe.whitelist()
def coverage_view(name: str) -> dict:
	"""What one Warranty Coverage says today (`view`), for its form. A voided one covers nothing."""
	doc = frappe.get_doc(WARRANTY_COVERAGE, name)
	doc.check_permission("read")
	if doc.docstatus == 2:
		return view(rule.answer([], getdate(nowdate())))
	start = getdate(doc.start_date)
	row = SimpleNamespace(
		name=doc.name,
		start_date=start,
		customer=doc.customer,
		components=[
			ComponentEnd(
				component=part.component,
				end_date=getdate(part.end_date) if part.end_date else None,
				lifetime=bool(part.lifetime),
			)
			for part in doc.components
		],
	)
	# A coverage that starts on a day to come shows what it will say on that day, not "not covered".
	return view(rule.answer([row], max(getdate(nowdate()), start)))


def register(
	*,
	coverage_item: str,
	start_date: date | str,
	serial_no: str | None = None,
	customer: str | None = None,
	source_doctype: str | None = None,
	source_name: str | None = None,
	source_detail: str | None = None,
	submit: bool = True,
	use: str | None = None,
	components: list | None = None,
) -> str:
	"""Makes a Warranty Coverage and returns its name.

	`components` are its Components rows (each with `component`, `end_date`, `lifetime`). With none, each component's
	end is worked out from the terms of `coverage_item` for `use`, counted from `start_date`.
	With `submit` off the coverage stays a draft for a person to finish and submit; a coverage with no
	`serial_no` can only be a draft.
	"""
	coverage = frappe.get_doc(
		{
			"doctype": WARRANTY_COVERAGE,
			"coverage_item": coverage_item,
			"start_date": start_date,
			"serial_no": serial_no,
			"customer": customer,
			"use": use,
			"components": [
				{"component": row.component, "end_date": row.end_date, "lifetime": int(bool(row.lifetime))}
				for row in components or ()
			],
			"source_doctype": source_doctype,
			"source_name": source_name,
			"source_detail": source_detail,
		}
	)
	coverage.flags.ignore_permissions = True
	coverage.insert()
	if submit:
		coverage.submit()
	return coverage.name


def void(name: str, reason: str) -> None:
	"""Cancels a submitted coverage, with the reason. Nothing is deleted."""
	coverage = frappe.get_doc(WARRANTY_COVERAGE, name)
	coverage.void_reason = reason
	coverage.flags.ignore_permissions = True
	coverage.cancel()


def void_serial(serial_no: str, reason: str) -> list[str]:
	"""Voids every submitted coverage of the unit: its standard warranty and its plans."""
	return _void_all({"serial_no": serial_no}, reason)


def void_by_source(
	source_doctype: str,
	source_name: str,
	reason: str,
	coverage_item: str | None = None,
	source_detail: str | None = None,
) -> list[str]:
	"""Voids the submitted coverage a document made, or only the part of it for `coverage_item` and the
	document's line `source_detail`. The drafts it matches never became coverage: they are deleted, and the framework
	keeps them in Deleted Document."""
	filters = {"source_doctype": source_doctype, "source_name": source_name}
	if coverage_item:
		filters["coverage_item"] = coverage_item
	if source_detail:
		filters["source_detail"] = source_detail
	for name in frappe.get_all(WARRANTY_COVERAGE, filters={**filters, "docstatus": 0}, pluck="name"):
		frappe.delete_doc(WARRANTY_COVERAGE, name, ignore_permissions=True)
	return _void_all(filters, reason)


def move(
	from_serial: str,
	to_serial: str,
	reason: str,
	source_doctype: str | None = None,
	source_name: str | None = None,
) -> list[str]:
	"""Takes the coverage of `from_serial` over to `to_serial`, the unit that replaces it. Returns the names of
	the new coverages. The old ones are voided with `reason`.

	The new coverage keeps the old use and end dates, component by component (a replacement is not a new sale).

	When `from_serial` has no submitted coverage left because an earlier move with the same `reason` voided it
	(the replacement's delivery was cancelled, and it is delivered again), the new coverage takes the dates of
	the coverage that move voided, which stays voided.
	"""
	moved = []
	for old in _rows(from_serial, (1,)) or _moved_before(from_serial, reason):
		moved.append(
			register(
				coverage_item=old.coverage_item,
				start_date=old.start_date,
				serial_no=to_serial,
				customer=old.customer,
				source_doctype=source_doctype,
				source_name=source_name,
				use=old.use,
				components=old.components,
			)
		)
		if old.docstatus == 1:
			void(old.name, _("{0}: moved to {1}").format(reason, to_serial))
	return moved


def transfer(serial_no: str, to_customer: str, reason: str) -> list[str]:
	"""Takes the coverage of `serial_no` over to its new owner `to_customer`: the coverage follows the unit. Returns the
	names of the new coverages. Each submitted coverage is made again for the new owner, with the same Item, use, dates
	(component by component) and source (so a cancelled invoice or a credit note still finds it), and the old one is
	voided with `reason`. A coverage that is void already stays void.
	"""
	moved = []
	for old in _rows(serial_no, (1,)):
		moved.append(
			register(
				coverage_item=old.coverage_item,
				start_date=old.start_date,
				serial_no=serial_no,
				customer=to_customer,
				source_doctype=old.source_doctype,
				source_name=old.source_name,
				source_detail=old.source_detail,
				use=old.use,
				components=old.components,
			)
		)
		void(old.name, _("Transferred to {0}: {1}").format(to_customer, reason))
	return moved


def _moved_before(serial_no: str, reason: str) -> list:
	return with_components(
		frappe.get_all(
			WARRANTY_COVERAGE,
			filters={
				"serial_no": serial_no,
				"docstatus": 2,
				"void_reason": ("like", _("{0}: moved to {1}").format(reason, "%")),
			},
			fields=ROW_FIELDS,
			order_by="creation asc",
		)
	)


def restamp(serial_no: str) -> bool:
	"""Writes the Serial No's copy of its coverage. Returns True when it changed the Serial No.

	A unit that has never had a coverage is left as the ERP has it.
	"""
	rows = _rows(serial_no, (1, 2))
	if not rows:
		return False
	serial = frappe.db.get_value(SERIAL_NO, serial_no, SERIAL_FIELDS, as_dict=True)
	submitted = [row for row in rows if row.docstatus == 1]
	return serial is not None and _write_stamp(serial, submitted)


def restamp_all() -> int:
	"""The daily job: ends the coverage whose last day has passed, and restamps every managed unit, since
	"Under Warranty" turns into "Out of Warranty" with the date alone. Returns how many Serial Nos changed."""
	today = getdate(nowdate())
	_expire_finished(today)
	by_serial: dict[str, list] = {}
	for row in frappe.get_all(
		WARRANTY_COVERAGE,
		filters={"serial_no": ("is", "set"), "docstatus": ("in", (1, 2))},
		fields=ROW_FIELDS,
		order_by="creation asc",
	):
		by_serial.setdefault(row.serial_no, []).append(row)
	with_components([row for rows in by_serial.values() for row in rows])
	names = list(by_serial)
	changed = 0
	for start in range(0, len(names), CHUNK):
		serials = frappe.get_all(
			SERIAL_NO, filters={"name": ("in", names[start : start + CHUNK])}, fields=SERIAL_FIELDS
		)
		for serial in serials:
			submitted = [row for row in by_serial[serial.name] if row.docstatus == 1]
			changed += _write_stamp(serial, submitted)
	return changed


def _rows(serial_no: str, docstatus: tuple[int, ...]) -> list:
	return with_components(
		frappe.get_all(
			WARRANTY_COVERAGE,
			filters={"serial_no": serial_no, "docstatus": ("in", docstatus)},
			fields=ROW_FIELDS,
			order_by="creation asc",
		)
	)


def with_components(rows: list) -> list:
	"""Puts each coverage row's Components rows on it, as `components`, in a few queries. Returns the rows."""
	names = [row.name for row in rows]
	by_parent: dict[str, list] = {}
	for start in range(0, len(names), CHUNK):
		for part in frappe.get_all(
			COMPONENT,
			filters={"parenttype": WARRANTY_COVERAGE, "parent": ("in", names[start : start + CHUNK])},
			fields=COMPONENT_FIELDS,
			order_by="idx asc",
		):
			by_parent.setdefault(part.parent, []).append(part)
	for row in rows:
		row.components = by_parent.get(row.name, [])
	return rows


def _void_all(filters: dict, reason: str) -> list[str]:
	names = frappe.get_all(WARRANTY_COVERAGE, filters={**filters, "docstatus": 1}, pluck="name")
	for name in names:
		void(name, reason)
	return names


def _expire_finished(today: date) -> None:
	rows = frappe.get_all(
		WARRANTY_COVERAGE,
		filters={"docstatus": 1, "status": rule.ACTIVE},
		fields=["name"],
	)
	for row in with_components(rows):
		if rule.status_of(today, row.components) == rule.EXPIRED:
			frappe.db.set_value(WARRANTY_COVERAGE, row.name, "status", rule.EXPIRED, update_modified=False)


def _write_stamp(serial, submitted: list) -> bool:
	"""Writes what differs. The Serial No's `modified` stays as it was: this is a copy, not an edit.
	The customer is the newest coverage's; a unit in stock with no coverage has none."""
	stamp = rule.stamp(submitted)
	values = {
		"warranty_expiry_date": stamp.warranty_expiry_date,
		"maintenance_status": _maintenance_status(stamp.warranty_expiry_date, serial.amc_expiry_date),
	}
	if stamp.customer:
		values["customer"] = stamp.customer
	elif serial.warehouse:
		# The ERP clears the customer of a unit that is in stock. With no coverage left to name one, so do we.
		values["customer"] = None
	changed = {field: value for field, value in values.items() if serial.get(field) != value}
	if changed:
		frappe.db.set_value(SERIAL_NO, serial.name, changed, update_modified=False)
	return bool(changed)


def _maintenance_status(warranty_expiry_date: date | None, amc_expiry_date: date | None) -> str | None:
	"""The ERP's own rule for the status, so the copy and a saved Serial No agree."""
	from erpnext.stock.doctype.serial_no.serial_no import SerialNo

	unit = frappe._dict(
		warranty_expiry_date=warranty_expiry_date, amc_expiry_date=amc_expiry_date, maintenance_status=None
	)
	SerialNo.set_maintenance_status(unit)
	return unit.maintenance_status
