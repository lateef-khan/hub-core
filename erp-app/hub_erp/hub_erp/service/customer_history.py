# License: MIT
"""The History of the Customer 360 summary (`customer_360.history_page`), read a page at a time at the database.

The History is every event of the customer's units (the Serial Nos with the customer) and the customer's cases and returns
that name none of them, newest day first. Each kind of event is a source in `SOURCES`: one query, newest first, that starts
right after where the last page ended and stops a row or two past a page. A page merges the sources and keeps its first rows,
so it reads one page from each source and never the whole history, however many units and cases the customer has: a
source finds the customer's units by a subquery on Serial No `customer` (indexed, `serial_no_index.py`), and reads the lines
of a return or a visit for the rows of the page only.

The order: the newest day first; within a day, the later source of `SOURCES` first; within a source, the latest `when`
first, then the latest row name, then the units of that row by Serial No. A page ends with the place of its last row
(`next_start`, `[rank, when, key, serial_no]` as JSON): the next page starts right after it in that order.

The sources are those of a unit's history that hub_erp has (`history_sources.py`), read for all the customer's units at once,
with the caller's rights. A source a company app adds under `hub_erp_service_history` reads one unit at a time, so it cannot
be paged here: it shows in the unit's Service History report.
"""

import json
from datetime import date, datetime, timedelta
from typing import NamedTuple

import frappe
from frappe import _

from hub_erp.service.coverage import with_components
from hub_erp.service.history_sources import coverage_detail, shorten
from hub_erp.service.types.history_event import HistoryEvent

SERIAL_NO = "Serial No"
ISSUE = "Issue"
RMA = "RMA"
RMA_ITEM = "RMA Item"
TASK = "Task"
WARRANTY_CLAIM = "Warranty Claim"
WARRANTY_COVERAGE = "Warranty Coverage"
MAINTENANCE_VISIT = "Maintenance Visit"
MAINTENANCE_VISIT_PURPOSE = "Maintenance Visit Purpose"
STOCK_ENTRY = "Serial and Batch Entry"

# The customer's units, the returns that have a line for one (sent back or sent out to replace one), and the Maintenance
# Visits that name one, as subqueries.
UNITS = "select `name` from `tabSerial No` where `customer` = %(customer)s"
RMAS_OF_UNITS = (
	f"select `parent` from `tabRMA Item` where `parenttype` = 'RMA' and `serial_no` in ({UNITS})"
	" union "
	f"select `parent` from `tabRMA Item` where `parenttype` = 'RMA' and `replacement_serial_no` in ({UNITS})"
)
VISITS_OF_UNITS = (
	"select `parent` from `tabMaintenance Visit Purpose` where `parenttype` = 'Maintenance Visit'"
	f" and `serial_no` in ({UNITS})"
)


class Found(NamedTuple):
	"""An event a source found. `key` is the name of the row it was read from; `serial_no` the unit it belongs to."""

	event: HistoryEvent
	key: str
	serial_no: str | None


class Place(NamedTuple):
	"""The place of a row in the History: the rank of its source, its `when`, its row and its unit."""

	rank: int
	when: date | datetime
	key: str
	serial_no: str | None


class Bound(NamedTuple):
	"""Where a source starts. With `key`: at its row of `when` named `key`, without that row's units up to `serial_no`
	(all of them when `serial_no` is None). Without `key`: before `when`."""

	when: date | datetime
	key: str | None = None
	serial_no: str | None = None


class Customer:
	"""The customer whose History is read, and whether the caller may read their units."""

	def __init__(self, name: str):
		self.name = name
		self.reads_units = frappe.has_permission(SERIAL_NO, "read")

	def units_among(self, serial_nos) -> set[str]:
		"""Those of `serial_nos` that are the customer's units the caller may read."""
		wanted = list({serial_no for serial_no in serial_nos if serial_no})
		if not wanted or not self.reads_units:
			return set()
		return set(
			frappe.get_list(
				SERIAL_NO, filters={"customer": self.name, "name": ("in", wanted)}, pluck="name", limit=0
			)
		)

	def readable(self, doctype: str, rows: list, unit: str | None = None) -> list:
		"""The `rows` of `doctype` the caller may read, and with `unit` only those whose unit is one of the customer's they
		may read."""
		if not rows:
			return []
		names = set(
			frappe.get_list(
				doctype, filters={"name": ("in", [row.name for row in rows])}, pluck="name", limit=0
			)
		)
		units = self.units_among(row[unit] for row in rows) if unit else None

		return [row for row in rows if row.name in names and (units is None or row[unit] in units)]


def page(customer: str, start, length: int) -> dict:
	"""The `length` events of `customer` after `start` (a `next_start`; empty or 0 for the first page), as
	`{rows, next_start}`. Each row has `serial_no` when it belongs to a unit."""
	after = place_of(start)
	reading = Customer(customer)
	found = []
	for rank, source in enumerate(SOURCES):
		bound = bound_for(after, rank)
		mine = [item for item in source(reading, bound, length) if is_after(bound, item)]
		found += [(rank, position, item) for position, item in enumerate(mine)]

	found.sort(key=lambda row: (-day_of(row[2].event.when).toordinal(), -row[0], row[1]))
	shown = found[:length]
	last = shown[-1] if shown else None

	return {
		"rows": [row_of(item) for _rank, _position, item in shown],
		"next_start": json.dumps([last[0], last[2].event.when.isoformat(), last[2].key, last[2].serial_no])
		if len(found) > length
		else None,
	}


def place_of(start) -> Place | None:
	if start in (None, "", 0, "0"):
		return None
	rank, when, key, serial_no = json.loads(start)

	return Place(
		rank, datetime.fromisoformat(when) if "T" in when else date.fromisoformat(when), key, serial_no
	)


def bound_for(after: Place | None, rank: int) -> Bound | None:
	"""Where the source of `rank` starts for the page after `after`: a later source has shown that day already, an
	earlier one has not started it."""
	if after is None:
		return None
	day = day_of(after.when)
	if rank > after.rank:
		return Bound(day)
	if rank < after.rank:
		return Bound(day + timedelta(days=1))
	return Bound(after.when, after.key, after.serial_no)


def is_after(bound: Bound | None, item: Found) -> bool:
	"""Whether `item` comes after `bound`. The source read the row of `bound` again; its units up to `bound` are shown."""
	if bound is None or bound.key is None or item.key != bound.key:
		return True
	return bound.serial_no is not None and (item.serial_no or "") > bound.serial_no


def day_of(when: date | datetime) -> date:
	return when.date() if isinstance(when, datetime) else when


def row_of(item: Found) -> dict:
	event = item.event
	return {
		"when": event.when.isoformat(),
		"kind": event.kind,
		"doctype": event.doctype,
		"name": event.name,
		"status": event.status,
		"detail": event.detail,
		"serial_no": item.serial_no,
	}


def keyset(when: str, bound: Bound | None) -> tuple[str, dict]:
	"""The condition and its values that start a read newest first by `when`, then by name, at `bound`."""
	if bound is None:
		return "", {}
	if bound.key is None:
		return f" and `{when}` < %(bound_when)s", {"bound_when": bound.when}
	return (
		f" and (`{when}` < %(bound_when)s or (`{when}` = %(bound_when)s and `name` <= %(bound_key)s))",
		{"bound_when": bound.when, "bound_key": bound.key},
	)


def rows_after(customer: Customer, table, when, where, fields, bound, limit, keep) -> list:
	"""The rows of `table` that `where` matches, from `bound` on, newest first by `when`, then by name: `limit` + 2 of
	them when there are that many, so a page has a row past its end once the row of `bound` is dropped. `keep(rows)` gives
	those the caller may see; the read goes on until enough are kept. `where` may use `%(customer)s`."""
	columns = ", ".join(f"`{field}`" for field in ("name", when, *fields))
	rows, seen = [], set()
	while True:
		since, values = keyset(when, bound)
		batch = frappe.db.sql(
			f"select {columns} from `tab{table}` where `{when}` is not null and ({where}){since}"
			f" order by `{when}` desc, `name` desc limit {limit + 2}",
			{"customer": customer.name, **values},
			as_dict=True,
		)
		rows += keep([row for row in batch if row.name not in seen])
		seen.update(row.name for row in batch)

		if len(batch) < limit + 2 or len(rows) >= limit + 2:
			return rows
		bound = Bound(batch[-1][when], batch[-1].name)


# --- the sources: each `source(customer, bound, limit)` gives its events from `bound` on, in the order of the History ---


def loose_rmas(customer: Customer, bound, limit) -> list[Found]:
	"""The customer's returns that were not cancelled and have no line for one of their units."""
	if not frappe.has_permission(RMA, "read"):
		return []
	where = "`customer` = %(customer)s and `docstatus` < 2"
	if customer.reads_units:
		where += f" and `name` not in ({RMAS_OF_UNITS})"
	rows = rows_after(
		customer,
		RMA,
		"posting_date",
		where,
		["status"],
		bound,
		limit,
		lambda rows: customer.readable(RMA, rows),
	)

	return [
		Found(
			HistoryEvent(when=row.posting_date, kind=_("RMA"), doctype=RMA, name=row.name, status=row.status),
			row.name,
			None,
		)
		for row in rows
	]


def loose_issues(customer: Customer, bound, limit) -> list[Found]:
	"""The customer's cases that name no unit."""
	if not frappe.has_permission(ISSUE, "read"):
		return []
	rows = rows_after(
		customer,
		ISSUE,
		"opening_date",
		"`customer` = %(customer)s and ifnull(`serial_no`, '') = ''",
		["status", "subject"],
		bound,
		limit,
		lambda rows: customer.readable(ISSUE, rows),
	)

	return [Found(issue_event(row), row.name, None) for row in rows]


def stock_moves(customer: Customer, bound, limit) -> list[Found]:
	"""Each stock movement of a unit whose document the caller may read."""
	if not customer.reads_units:
		return []

	def keep(rows):
		units = customer.units_among(row.serial_no for row in rows)
		return [
			row
			for row in rows
			if row.serial_no in units and frappe.has_permission(row.voucher_type, "read", row.voucher_no)
		]

	rows = rows_after(
		customer,
		STOCK_ENTRY,
		"posting_datetime",
		f"`serial_no` in ({UNITS}) and `is_cancelled` = 0",
		["serial_no", "voucher_type", "voucher_no", "type_of_transaction", "warehouse"],
		bound,
		limit,
		keep,
	)

	return [
		Found(
			HistoryEvent(
				when=row.posting_datetime,
				kind=_("Stock Out") if row.type_of_transaction == "Outward" else _("Stock In"),
				doctype=row.voucher_type,
				name=row.voucher_no,
				detail=row.warehouse,
			),
			row.name,
			row.serial_no,
		)
		for row in rows
	]


def coverage(customer: Customer, bound, limit) -> list[Found]:
	"""Each submitted or voided Warranty Coverage of a unit, from its start date."""
	if not customer.reads_units or not frappe.has_permission(WARRANTY_COVERAGE, "read"):
		return []
	rows = rows_after(
		customer,
		WARRANTY_COVERAGE,
		"start_date",
		f"`serial_no` in ({UNITS}) and `docstatus` in (1, 2)",
		["serial_no", "coverage_item", "status"],
		bound,
		limit,
		lambda rows: customer.readable(WARRANTY_COVERAGE, rows, "serial_no"),
	)

	return [
		Found(
			HistoryEvent(
				when=row.start_date,
				kind=_("Coverage"),
				doctype=WARRANTY_COVERAGE,
				name=row.name,
				status=row.status,
				detail=coverage_detail(row),
			),
			row.name,
			row.serial_no,
		)
		for row in with_components(rows)
	]


def installation(customer: Customer, bound, limit) -> list[Found]:
	"""The installation each unit records (`installation.py`)."""
	if not customer.reads_units:
		return []
	rows = rows_after(
		customer,
		SERIAL_NO,
		"installation_date",
		"`customer` = %(customer)s",
		["installation_note", "installed_at"],
		bound,
		limit,
		lambda rows: customer.readable(SERIAL_NO, rows),
	)
	found = []
	for row in rows:
		linked = row.installation_note and frappe.has_permission(
			"Installation Note", "read", row.installation_note
		)
		event = HistoryEvent(
			when=row.installation_date,
			kind=_("Installed"),
			doctype="Installation Note" if linked else None,
			name=row.installation_note if linked else None,
			detail=row.installed_at,
		)
		found.append(Found(event, row.name, row.name))

	return found


def issues(customer: Customer, bound, limit) -> list[Found]:
	"""Each case that names a unit."""
	if not (
		customer.reads_units
		and frappe.has_permission(ISSUE, "read")
		and frappe.get_meta(ISSUE).has_field("serial_no")
	):
		return []
	rows = rows_after(
		customer,
		ISSUE,
		"opening_date",
		f"`serial_no` in ({UNITS})",
		["serial_no", "status", "subject"],
		bound,
		limit,
		lambda rows: customer.readable(ISSUE, rows, "serial_no"),
	)

	return [Found(issue_event(row), row.name, row.serial_no) for row in rows]


def rmas(customer: Customer, bound, limit) -> list[Found]:
	"""Each return that was not cancelled and has a line for a unit, once for each of its units."""
	if not customer.reads_units or not frappe.has_permission(RMA, "read"):
		return []

	def keep(rows):
		rows = customer.readable(RMA, rows)
		lines = (
			frappe.get_all(
				RMA_ITEM,
				filters={"parenttype": RMA, "parent": ("in", [row.name for row in rows])},
				fields=["parent", "serial_no", "rma_type", "replacement_serial_no"],
				order_by="idx asc",
			)
			if rows
			else []
		)
		mine = customer.units_among(
			serial_no for line in lines for serial_no in (line.serial_no, line.replacement_serial_no)
		)
		units: dict[str, dict[str, str]] = {}
		for line in lines:
			if line.serial_no in mine:
				units.setdefault(line.parent, {}).setdefault(line.serial_no, line.rma_type)
			if line.replacement_serial_no in mine:
				units.setdefault(line.parent, {}).setdefault(
					line.replacement_serial_no, _("Replaces {0}").format(line.serial_no)
				)
		return [{**row, "units": units[row.name]} for row in rows if row.name in units]

	rows = rows_after(
		customer,
		RMA,
		"posting_date",
		f"`docstatus` < 2 and `name` in ({RMAS_OF_UNITS})",
		["status"],
		bound,
		limit,
		keep,
	)

	return [
		Found(
			HistoryEvent(
				when=row["posting_date"],
				kind=_("RMA"),
				doctype=RMA,
				name=row["name"],
				status=row["status"],
				detail=row["units"][serial_no],
			),
			row["name"],
			serial_no,
		)
		for row in rows
		for serial_no in sorted(row["units"])
	]


def warranty_claims(customer: Customer, bound, limit) -> list[Found]:
	"""Each Warranty Claim of a unit that was not cancelled."""
	if not customer.reads_units or not frappe.has_permission(WARRANTY_CLAIM, "read"):
		return []
	rows = rows_after(
		customer,
		WARRANTY_CLAIM,
		"complaint_date",
		f"`serial_no` in ({UNITS}) and `docstatus` < 2",
		["serial_no", "status", "complaint"],
		bound,
		limit,
		lambda rows: customer.readable(WARRANTY_CLAIM, rows, "serial_no"),
	)

	return [
		Found(
			HistoryEvent(
				when=row.complaint_date,
				kind=_("Warranty Claim"),
				doctype=WARRANTY_CLAIM,
				name=row.name,
				status=row.status,
				detail=shorten(row.complaint),
			),
			row.name,
			row.serial_no,
		)
		for row in rows
	]


def visits_on(when: str, where: str):
	"""The source of the visits (Tasks, `visits.py`) of the units dated by `when`: a visit is on the day it was done,
	else the day it was planned, else the day it was made, so each of those days is its own source."""

	def visits(customer: Customer, bound, limit) -> list[Found]:
		if not (
			customer.reads_units
			and frappe.has_permission(TASK, "read")
			and frappe.get_meta(TASK).has_field("serial_no")
		):
			return []
		rows = rows_after(
			customer,
			TASK,
			when,
			f"`serial_no` in ({UNITS}) and `status` != 'Cancelled'{where}",
			["serial_no", "subject", "status", "completion_status", "work_done"],
			bound,
			limit,
			lambda rows: customer.readable(TASK, rows, "serial_no"),
		)

		return [
			Found(
				HistoryEvent(
					when=row[when],
					kind=_("Visit"),
					doctype=TASK,
					name=row.name,
					status=row.completion_status or row.status,
					detail=shorten(row.work_done or row.subject),
				),
				row.name,
				row.serial_no,
			)
			for row in rows
		]

	return visits


def maintenance_visits(customer: Customer, bound, limit) -> list[Found]:
	"""Each Maintenance Visit that names a unit in one of its purposes, once for each of its units."""
	if not customer.reads_units or not frappe.has_permission(MAINTENANCE_VISIT, "read"):
		return []

	def keep(rows):
		rows = customer.readable(MAINTENANCE_VISIT, rows)
		purposes = (
			frappe.get_all(
				MAINTENANCE_VISIT_PURPOSE,
				filters={"parenttype": MAINTENANCE_VISIT, "parent": ("in", [row.name for row in rows])},
				fields=["parent", "serial_no", "work_done"],
				order_by="idx asc",
			)
			if rows
			else []
		)
		mine = customer.units_among(purpose.serial_no for purpose in purposes)
		work: dict[str, dict[str, str]] = {}
		for purpose in purposes:
			if purpose.serial_no in mine:
				work.setdefault(purpose.parent, {})[purpose.serial_no] = purpose.work_done
		return [{**row, "units": work[row.name]} for row in rows if row.name in work]

	rows = rows_after(
		customer,
		MAINTENANCE_VISIT,
		"mntc_date",
		f"`docstatus` < 2 and `name` in ({VISITS_OF_UNITS})",
		["status", "completion_status"],
		bound,
		limit,
		keep,
	)

	return [
		Found(
			HistoryEvent(
				when=row["mntc_date"],
				kind=_("Maintenance Visit"),
				doctype=MAINTENANCE_VISIT,
				name=row["name"],
				status=row["completion_status"] or row["status"],
				detail=shorten(row["units"][serial_no]),
			),
			row["name"],
			serial_no,
		)
		for row in rows
		for serial_no in sorted(row["units"])
	]


def issue_event(row) -> HistoryEvent:
	return HistoryEvent(
		when=row.opening_date,
		kind=_("Issue"),
		doctype=ISSUE,
		name=row.name,
		status=row.status,
		detail=shorten(row.subject),
	)


# Within a day a later source comes first: a unit's sources in the order its life goes, as in `history.py`, after the
# customer's returns and cases that name no unit.
SOURCES = (
	loose_rmas,
	loose_issues,
	stock_moves,
	coverage,
	installation,
	issues,
	rmas,
	warranty_claims,
	visits_on("creation", " and `completed_on` is null and `exp_start_date` is null"),
	visits_on("exp_start_date", " and `completed_on` is null"),
	visits_on("completed_on", ""),
	maintenance_visits,
)
