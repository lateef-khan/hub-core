# License: MIT
"""The History of the Customer 360 summary (`customer_360.history_page`), read a page at a time at the database.

The History is every event of the customer's units (the Serial Nos with the customer) and the customer's cases and returns
that name none of them, newest day first. Each kind of event is a source in `SOURCES`: one query, newest first, that starts
right after where the last page ended and stops a row or two past a page. A page merges the sources and keeps its first rows,
so it reads one page from each source and never the whole history, however many units and cases the customer has.

The order: the newest day first; within a day, the later source of `SOURCES` first; within a source, the latest `when`
first, then the latest row name, then the units of that row by Serial No. A page ends with the place of its last row
(`next_start`, `[rank, when, key, serial_no]` as JSON): the next page starts right after it in that order.

The sources are those of a unit's history that hub_erp has (`history_sources.py`), read for all the customer's units at once,
with the caller's rights. A source a company app adds under `hub_erp_service_history` reads one unit at a time, so it cannot
be paged here: it shows in the unit's Service History report.
"""

import json
from datetime import date, datetime, timedelta
from functools import cached_property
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
STOCK_ENTRY = "Serial and Batch Entry"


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
	"""What the sources of one page share: the customer, their units, and the returns that have a line for one."""

	def __init__(self, name: str):
		self.name = name
		self.units = (
			frappe.get_list(SERIAL_NO, filters={"customer": name}, pluck="name", limit=0)
			if frappe.has_permission(SERIAL_NO, "read")
			else []
		)

	@cached_property
	def unit_rmas(self) -> dict[str, dict[str, str]]:
		"""The returns that have a line for one of the units, sent back or sent out to replace one, as
		`{rma: {serial_no: detail}}`."""
		if not self.units or not frappe.has_permission(RMA, "read"):
			return {}
		lines = frappe.get_all(
			RMA_ITEM,
			filters={"parenttype": RMA},
			or_filters=[["serial_no", "in", self.units], ["replacement_serial_no", "in", self.units]],
			fields=["parent", "serial_no", "rma_type", "replacement_serial_no"],
		)
		mine = set(self.units)
		by_rma: dict[str, dict[str, str]] = {}
		for line in lines:
			if line.serial_no in mine:
				by_rma.setdefault(line.parent, {}).setdefault(line.serial_no, line.rma_type)
			if line.replacement_serial_no in mine:
				by_rma.setdefault(line.parent, {}).setdefault(
					line.replacement_serial_no, _("Replaces {0}").format(line.serial_no)
				)

		return by_rma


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


def keyset(when: str, bound: Bound | None) -> tuple[list, list | None]:
	"""The filters and the or-filters that start a read newest first by `when`, then by name, at `bound`."""
	since = [[when, "is", "set"]]
	if bound is None:
		return since, None
	if bound.key is None:
		return [*since, [when, "<", bound.when]], None
	return [*since, [when, "<=", bound.when]], [[when, "<", bound.when], ["name", "<=", bound.key]]


def rows_after(doctype, when, filters, fields, bound, limit, read=None, keep=None) -> list:
	"""The rows of `doctype` that `filters` match, from `bound` on, newest first by `when`, then by name: `limit` + 2 of
	them when there are that many, so a page has a row past its end once the row of `bound` is dropped. `keep` drops a
	row the caller may not see; the read goes on until enough are kept."""
	read = read or frappe.get_list
	rows, seen = [], set()
	while True:
		since, or_filters = keyset(when, bound)
		batch = read(
			doctype,
			filters=[*filters, *since],
			or_filters=or_filters,
			fields=["name", when, *fields],
			order_by=f"{when} desc, name desc",
			limit=limit + 2,
		)
		rows += [row for row in batch if row.name not in seen and (keep is None or keep(row))]
		seen.update(row.name for row in batch)

		if len(batch) < limit + 2 or len(rows) >= limit + 2:
			return rows
		bound = Bound(batch[-1][when], batch[-1].name)


# --- the sources: each `source(customer, bound, limit)` gives its events from `bound` on, in the order of the History ---


def loose_rmas(customer: Customer, bound, limit) -> list[Found]:
	"""The customer's returns that were not cancelled and have no line for one of their units."""
	if not frappe.has_permission(RMA, "read"):
		return []
	filters = [["customer", "=", customer.name], ["docstatus", "<", 2]]
	if customer.unit_rmas:
		filters.append(["name", "not in", list(customer.unit_rmas)])
	rows = rows_after(RMA, "posting_date", filters, ["status"], bound, limit)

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
		ISSUE,
		"opening_date",
		[["customer", "=", customer.name], ["serial_no", "is", "not set"]],
		["status", "subject"],
		bound,
		limit,
	)

	return [Found(issue_event(row), row.name, None) for row in rows]


def stock_moves(customer: Customer, bound, limit) -> list[Found]:
	"""Each stock movement of a unit whose document the caller may read."""
	if not customer.units:
		return []
	rows = rows_after(
		STOCK_ENTRY,
		"posting_datetime",
		[["serial_no", "in", customer.units], ["is_cancelled", "=", 0]],
		["serial_no", "voucher_type", "voucher_no", "type_of_transaction", "warehouse"],
		bound,
		limit,
		read=frappe.get_all,
		keep=lambda row: frappe.has_permission(row.voucher_type, "read", row.voucher_no),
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
	if not customer.units or not frappe.has_permission(WARRANTY_COVERAGE, "read"):
		return []
	rows = rows_after(
		WARRANTY_COVERAGE,
		"start_date",
		[["serial_no", "in", customer.units], ["docstatus", "in", (1, 2)]],
		["serial_no", "coverage_item", "status"],
		bound,
		limit,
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
	if not customer.units:
		return []
	rows = rows_after(
		SERIAL_NO,
		"installation_date",
		[["customer", "=", customer.name]],
		["installation_note", "installed_at"],
		bound,
		limit,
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
		customer.units
		and frappe.has_permission(ISSUE, "read")
		and frappe.get_meta(ISSUE).has_field("serial_no")
	):
		return []
	rows = rows_after(
		ISSUE,
		"opening_date",
		[["serial_no", "in", customer.units]],
		["serial_no", "status", "subject"],
		bound,
		limit,
	)

	return [Found(issue_event(row), row.name, row.serial_no) for row in rows]


def rmas(customer: Customer, bound, limit) -> list[Found]:
	"""Each return that was not cancelled and has a line for a unit, once for each of its units."""
	units = customer.unit_rmas
	if not units:
		return []
	rows = rows_after(
		RMA, "posting_date", [["name", "in", list(units)], ["docstatus", "<", 2]], ["status"], bound, limit
	)

	return [
		Found(
			HistoryEvent(
				when=row.posting_date,
				kind=_("RMA"),
				doctype=RMA,
				name=row.name,
				status=row.status,
				detail=units[row.name][serial_no],
			),
			row.name,
			serial_no,
		)
		for row in rows
		for serial_no in sorted(units[row.name])
	]


def warranty_claims(customer: Customer, bound, limit) -> list[Found]:
	"""Each Warranty Claim of a unit that was not cancelled."""
	if not customer.units or not frappe.has_permission(WARRANTY_CLAIM, "read"):
		return []
	rows = rows_after(
		WARRANTY_CLAIM,
		"complaint_date",
		[["serial_no", "in", customer.units], ["docstatus", "<", 2]],
		["serial_no", "status", "complaint"],
		bound,
		limit,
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


def visits_on(when: str, filters: list):
	"""The source of the visits (Tasks, `visits.py`) of the units dated by `when`: a visit is on the day it was done,
	else the day it was planned, else the day it was made, so each of those days is its own source."""

	def visits(customer: Customer, bound, limit) -> list[Found]:
		if not (
			customer.units
			and frappe.has_permission(TASK, "read")
			and frappe.get_meta(TASK).has_field("serial_no")
		):
			return []
		rows = rows_after(
			TASK,
			when,
			[["serial_no", "in", customer.units], ["status", "!=", "Cancelled"], *filters],
			["serial_no", "subject", "status", "completion_status", "work_done"],
			bound,
			limit,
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
	if not customer.units or not frappe.has_permission(MAINTENANCE_VISIT, "read"):
		return []
	work: dict[str, dict[str, str]] = {}
	for purpose in frappe.get_all(
		"Maintenance Visit Purpose",
		filters={"parenttype": MAINTENANCE_VISIT, "serial_no": ("in", customer.units)},
		fields=["parent", "serial_no", "work_done"],
	):
		work.setdefault(purpose.parent, {})[purpose.serial_no] = purpose.work_done
	if not work:
		return []
	rows = rows_after(
		MAINTENANCE_VISIT,
		"mntc_date",
		[["name", "in", list(work)], ["docstatus", "<", 2]],
		["status", "completion_status"],
		bound,
		limit,
	)

	return [
		Found(
			HistoryEvent(
				when=row.mntc_date,
				kind=_("Maintenance Visit"),
				doctype=MAINTENANCE_VISIT,
				name=row.name,
				status=row.completion_status or row.status,
				detail=shorten(work[row.name][serial_no]),
			),
			row.name,
			serial_no,
		)
		for row in rows
		for serial_no in sorted(work[row.name])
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
	visits_on("creation", [["completed_on", "is", "not set"], ["exp_start_date", "is", "not set"]]),
	visits_on("exp_start_date", [["completed_on", "is", "not set"]]),
	visits_on("completed_on", []),
	maintenance_visits,
)
