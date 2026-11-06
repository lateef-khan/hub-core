# License: MIT
"""The calls of the Customer 360 summary at the top of the Customer form (`public/js/customer.js`) and of the search box of the
Customer list (`public/js/customer_list.js`): `find(query)` picks the customers; `get(customer)`, `machines_page` and
`history_page` give everything the summary shows for one.

The summary does not read everything up front, since a customer can own thousands of units. `get` gives what the first
paint needs:

- `customer`, `hidden`, `chat_url` and `orders` (the open Sales Orders).
- `now`: the counts of the "Right now" card, counted by the database.
- `machines`: the first page of the Machines card, and how many units the customer has in all.

The two long lists are read a page at a time, as the card is scrolled (the shared virtual list, `public/js/virtual_list/`).
A page is `{rows, total, next_start}`: `next_start` is the `start` of the next page, None on the last.

- `machines_page`: each unit (Item Code, then Serial No) with its coverage, its open case, claim and return, and the one
  next step the summary offers: "Make claim" for a unit with an open case and no claim, "Start RMA" for a unit with no open work
  at all. Only the units of the page are asked about their work, not the customer's whole list.
- `history_page`: the Service History of the customer's first units (`history.events_for`, so every source a company app adds
  shows too), the customer's cases that name no unit, and their returns, newest first.

Every part is read with the caller's own rights, as in the summary. A part the caller may not read is empty and named in
`hidden`; the summary then offers no step it cannot be sure of (a unit is not called idle when the cases are unreadable).
The summary never saves anything: a step opens a draft in its form (`claims.make_warranty_claim`, `rma.actions.make_rma`).
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate

from hub_erp.service import customer_summary, history
from hub_erp.service.history_sources import shorten
from hub_erp.service.types.history_event import HistoryEvent

CUSTOMER = customer_summary.CUSTOMER
SERIAL_NO = customer_summary.SERIAL_NO
ISSUE = customer_summary.ISSUE
WARRANTY_CLAIM = customer_summary.WARRANTY_CLAIM
RMA = customer_summary.RMA
TASK = customer_summary.TASK
SALES_ORDER = "Sales Order"
RMA_ITEM = "RMA Item"

ORDER_DONE = ("Completed", "Cancelled", "Closed")
DRAFT = "Draft"

# A list is read this many rows at a time, and a caller can ask for fewer or at most `PAGE_MAX`.
PAGE_LENGTH = 20
PAGE_MAX = 100

# The history reads this many of the customer's units, since a source asks the database once for each unit, and this many
# of the customer's cases without a unit and of their returns.
HISTORY_UNITS = 25
HISTORY_LIMIT = 40

MAKE_CLAIM = "make_claim"
START_RMA = "start_rma"

# The search takes at least this many letters; a phone number is searched by its digits from `MIN_DIGITS` on.
MIN_QUERY = 2
MIN_DIGITS = 4
# The most rows the search gives: enough that the Customer list does not cut a long list of matches.
FIND_LIMIT = 200
# The documents whose number a person may type to find the customer. Each has a `customer` field.
FOUND_BY_NUMBER = (SERIAL_NO, SALES_ORDER, "Delivery Note", "Sales Invoice", ISSUE, WARRANTY_CLAIM, RMA)


@frappe.whitelist()
def get(customer: str) -> dict:
	"""What the first paint of the summary needs: `customer`, `hidden`, `now`, `orders`, `chat_url` and `machines`, the first
	page of the units (`machines_page`). Raises what `customer_summary.check_customer` raises: a caller who reads none of the
	customer's records is refused, and a customer that does not exist is not found."""
	customer_summary.check_customer(customer)
	hidden = []
	summary = {"customer": customer_summary.contact_of(customer, hidden)}
	summary["machines"] = machines_of(customer, 0, PAGE_LENGTH, hidden)
	summary["now"] = now_of(customer, hidden)
	summary["orders"] = orders_of(customer, hidden)
	summary["now"]["orders"] = len(summary["orders"])
	summary["chat_url"] = chat_url_of(customer)
	summary["hidden"] = hidden
	return summary


@frappe.whitelist()
def machines_page(customer: str, start: int = 0, page_length: int = PAGE_LENGTH) -> dict:
	"""The page of the customer's units from the `start`-th on, as `{rows, total, next_start}` (see `machines_of`)."""
	customer_summary.check_customer(customer)
	start, length = page_bounds(start, page_length)

	return machines_of(customer, start, length, [])


@frappe.whitelist()
def history_page(customer: str, start: int = 0, page_length: int = PAGE_LENGTH) -> dict:
	"""The page of the customer's history from the `start`-th event on, newest first, as `{rows, total, next_start}`. Each
	row has `serial_no` when it belongs to a unit. Each call reads the customer's events again and gives one slice of them,
	so an event that happens between two calls can move a row to the next page: the card ignores a row it has."""
	customer_summary.check_customer(customer)
	start, length = page_bounds(start, page_length)
	events = history_of(customer)

	return page_of(events[start : start + length], start, len(events))


def page_bounds(start, page_length) -> tuple[int, int]:
	"""The `start` and the length of a page as the caller asked for them: a start below 0 is 0, a length below 1 is the
	usual one, and none is above `PAGE_MAX`."""
	length = cint(page_length)

	return max(cint(start), 0), min(length if length >= 1 else PAGE_LENGTH, PAGE_MAX)


def page_of(rows: list, start: int, total: int) -> dict:
	"""`rows` read from `start` of `total` as a page. A page with no rows is the last, whatever `total` says."""
	reached = start + len(rows)

	return {"rows": rows, "total": total, "next_start": reached if rows and reached < total else None}


def machines_of(customer: str, start: int, length: int, hidden: list[str]) -> dict:
	"""A page of the customer's units, each with `case`, `claim` and `rma` (its open ones, or none) and `next`, the step
	the summary offers for it (`next_step`). The open work is asked for the units of the page only: it is the same work the
	unit would show in the whole list. A caller who may not read Serial No gets an empty page, and `hidden` names it."""
	units = customer_summary.units_of(customer, hidden, limit=length, start=start)
	if SERIAL_NO in hidden:
		return page_of([], start, 0)
	total = customer_summary.count_of(SERIAL_NO, {"customer": customer})
	serial_nos = [unit["serial_no"] for unit in units]
	hide_unreadable(hidden, ISSUE, WARRANTY_CLAIM, RMA)
	cases = open_cases_of(customer, serial_nos, hidden)
	claims = open_claims_of(customer, serial_nos, hidden)
	rmas = open_rmas_of(customer, serial_nos, hidden)
	known = not {ISSUE, WARRANTY_CLAIM, RMA} & set(hidden)
	may_claim = frappe.has_permission(WARRANTY_CLAIM, "create")
	may_return = known and frappe.has_permission(RMA, "create")
	rows = [
		{
			**unit,
			"case": cases.get(unit["serial_no"]),
			"claim": claims.get(unit["serial_no"]),
			"rma": rmas.get(unit["serial_no"]),
			"next": next_step(
				cases.get(unit["serial_no"]),
				claims.get(unit["serial_no"]),
				rmas.get(unit["serial_no"]),
				may_claim=may_claim,
				may_return=may_return,
			),
		}
		for unit in units
	]

	return page_of(rows, start, total)


def hide_unreadable(hidden: list[str], *doctypes: str) -> None:
	"""Names in `hidden` each of the `doctypes` the caller may not read."""
	hidden += [
		doctype
		for doctype in doctypes
		if doctype not in hidden and not frappe.has_permission(doctype, "read")
	]


def open_cases_of(customer: str, serial_nos: list[str], hidden: list[str]) -> dict[str, dict]:
	"""The latest open case of each of the units that has one."""
	if ISSUE in hidden or not serial_nos:
		return {}
	issues = frappe.get_list(
		ISSUE,
		filters={
			"customer": customer,
			"status": ("not in", customer_summary.ISSUE_DONE),
			"serial_no": ("in", serial_nos),
		},
		fields=["name", "subject", "status", "serial_no", "opening_date", "modified"],
		order_by="modified desc",
		limit=0,
	)
	cases = {}
	for issue in issues:
		cases.setdefault(issue["serial_no"], {**issue, "open": True})

	return cases


def open_claims_of(customer: str, serial_nos: list[str], hidden: list[str]) -> dict[str, dict]:
	"""The latest open claim of each of the units that has one."""
	if WARRANTY_CLAIM in hidden or not serial_nos:
		return {}
	claims = frappe.get_list(
		WARRANTY_CLAIM,
		filters={
			"customer": customer,
			"status": ("not in", customer_summary.CLAIM_DONE),
			"serial_no": ("in", serial_nos),
		},
		fields=["name", "status", "serial_no", "issue"],
		order_by="modified desc",
		limit=0,
	)
	latest = {}
	for claim in claims:
		latest.setdefault(claim["serial_no"], claim)

	return latest


def open_rmas_of(customer: str, serial_nos: list[str], hidden: list[str]) -> dict[str, dict]:
	"""The latest open return that has a line for each of the units that has one. The lines are the caller's to see, since
	the returns are read with the caller's rights."""
	if RMA in hidden or not serial_nos:
		return {}
	lines = frappe.get_all(
		RMA_ITEM,
		filters={"parenttype": RMA, "serial_no": ("in", serial_nos)},
		fields=["parent", "serial_no"],
	)
	if not lines:
		return {}
	rmas = frappe.get_list(
		RMA,
		filters={
			"customer": customer,
			"status": ("not in", customer_summary.RMA_DONE),
			"name": ("in", list({line.parent for line in lines})),
		},
		fields=["name", "status", "issue"],
		order_by="modified desc",
		limit=0,
	)
	units = {}
	for rma in rmas:
		for line in lines:
			if line.parent == rma["name"]:
				units.setdefault(line.serial_no, rma)

	return units


def now_of(customer: str, hidden: list[str]) -> dict:
	"""The counts of the "Right now" card, counted by the database, and 0 for the orders (the caller counts those it
	lists). A count of what the caller may not read is 0, and `hidden` names it."""
	open_filters = {
		ISSUE: {"customer": customer, "status": ("not in", customer_summary.ISSUE_DONE)},
		TASK: {
			"customer": customer,
			"warranty_claim": ("is", "set"),
			"status": ("not in", customer_summary.TASK_DONE),
		},
		RMA: {"customer": customer, "status": DRAFT},
	}
	hide_unreadable(hidden, ISSUE, TASK, RMA)
	counts = {
		doctype: 0 if doctype in hidden else customer_summary.count_of(doctype, filters)
		for doctype, filters in open_filters.items()
	}

	return {"cases": counts[ISSUE], "visits": counts[TASK], "draft_rmas": counts[RMA], "orders": 0}


def orders_of(customer: str, hidden: list[str]) -> list[dict]:
	"""The customer's Sales Orders that are not finished, newest first."""
	if not frappe.has_permission(SALES_ORDER, "read"):
		hidden.append(SALES_ORDER)
		return []
	return frappe.get_list(
		SALES_ORDER,
		filters={"customer": customer, "status": ("not in", ORDER_DONE)},
		fields=["name", "status", "transaction_date", "delivery_date", "grand_total", "currency"],
		order_by="transaction_date desc, modified desc",
		limit=0,
	)


def rma_units_of(rmas: list[dict], with_replacements: bool = False) -> dict[str, list[str]]:
	"""The units on the lines of each RMA, by RMA name, and with `with_replacements` the units sent out to replace them
	too. The RMAs were read with the caller's rights, so their lines are theirs to see."""
	if not rmas:
		return {}
	lines = frappe.get_all(
		RMA_ITEM,
		filters={
			"parent": ("in", [rma["name"] for rma in rmas]),
			"parenttype": RMA,
			"serial_no": ("is", "set"),
		},
		fields=["parent", "serial_no", *(["replacement_serial_no"] if with_replacements else [])],
	)
	units: dict[str, list[str]] = {}
	for line in lines:
		units.setdefault(line.parent, []).append(line.serial_no)
		if with_replacements and line.replacement_serial_no:
			units[line.parent].append(line.replacement_serial_no)
	return units


def next_step(case, claim, rma, may_claim: bool, may_return: bool) -> dict | None:
	"""The one step for a unit. A unit with a claim or a return open has its work under way: no step. A unit with an
	open case and no claim gets "Make claim" (from that case); a unit with no open work gets "Start RMA"."""
	if claim or rma:
		return None
	if case:
		return {"action": MAKE_CLAIM, "issue": case["name"]} if may_claim else None
	return {"action": START_RMA} if may_return else None


def chat_url_of(customer: str) -> str | None:
	"""The Conversation of the customer's latest case that has one, for the Open chat button."""
	if not frappe.has_permission(ISSUE, "read"):
		return None
	rows = frappe.get_list(
		ISSUE,
		filters={"customer": customer, "conversation_url": ("is", "set")},
		fields=["conversation_url"],
		order_by="modified desc",
		limit=1,
	)
	return rows[0].conversation_url if rows else None


def history_of(customer: str) -> list[dict]:
	"""The events of the customer, newest first. Each has `serial_no` when it belongs to a unit."""
	shown = shown_units_of(customer)
	events = [(event, serial_no) for serial_no in shown for event in history.events_for(serial_no)]
	events += [(event, None) for event in customer_events(customer, shown)]
	events.sort(key=lambda pair: getdate(pair[0].when), reverse=True)
	return [
		{
			"when": event.when.isoformat(),
			"kind": event.kind,
			"doctype": event.doctype,
			"name": event.name,
			"status": event.status,
			"detail": event.detail,
			"serial_no": serial_no,
		}
		for event, serial_no in events
	]


def shown_units_of(customer: str) -> list[str]:
	"""The first `HISTORY_UNITS` units of the customer (the order of the Machines card) whose history is read."""
	if not frappe.has_permission(SERIAL_NO, "read"):
		return []
	return frappe.get_list(
		SERIAL_NO,
		filters={"customer": customer},
		order_by="item_code asc, name asc",
		page_length=HISTORY_UNITS,
		pluck="name",
	)


def customer_events(customer: str, shown: list[str]) -> list[HistoryEvent]:
	"""What the histories of the `shown` units do not hold: the customer's cases that name no unit, and their returns
	with no line for a shown unit. A return with a line for a shown unit, sent back or sent out to replace one, is in that
	unit's history (`history_sources.rmas`)."""
	events = []
	if frappe.has_permission(ISSUE, "read"):
		events += [
			HistoryEvent(
				when=row.opening_date,
				kind=_("Issue"),
				doctype=ISSUE,
				name=row.name,
				status=row.status,
				detail=shorten(row.subject),
			)
			for row in frappe.get_list(
				ISSUE,
				filters={"customer": customer, "serial_no": ("is", "not set")},
				fields=["name", "opening_date", "status", "subject"],
				order_by="opening_date desc, creation desc",
				limit=HISTORY_LIMIT,
			)
		]
	if frappe.has_permission(RMA, "read"):
		rows = frappe.get_list(
			RMA,
			filters={"customer": customer, "docstatus": ("<", 2)},
			fields=["name", "posting_date", "status"],
			order_by="posting_date desc, creation desc",
			limit=HISTORY_LIMIT,
		)
		units = rma_units_of([{"name": row.name} for row in rows], with_replacements=True)
		events += [
			HistoryEvent(when=row.posting_date, kind=_("RMA"), doctype=RMA, name=row.name, status=row.status)
			for row in rows
			if not set(units.get(row.name, ())) & set(shown)
		]
	return events


@frappe.whitelist()
def find(query: str) -> list[dict]:
	"""The customers that a typed name, phone number, email, serial no or order number points at, as
	`{customer, customer_name, kind, match}`: `kind` says what was matched (Customer, Serial No, Sales Order, ...) and
	`match` is the text found. A customer comes once for each thing that points at it. Each DocType is read with the
	caller's rights, and one the caller may not read is skipped. At most `FIND_LIMIT` rows come back."""
	text = cstr(query).strip()
	if len(text) < MIN_QUERY:
		return []
	found = customers_matching(text, FIND_LIMIT)
	for doctype in FOUND_BY_NUMBER:
		if len(found) >= FIND_LIMIT:
			break
		found += documents_matching(doctype, text, FIND_LIMIT)
	return named(found)[:FIND_LIMIT]


def customers_matching(text: str, limit: int) -> list[dict]:
	if not frappe.has_permission(CUSTOMER, "read"):
		return []
	like = f"%{text}%"
	by = [[field, "like", like] for field in ("customer_name", "name", "email_id", "mobile_no")]
	digits = "".join(char for char in text if char.isdigit())
	if len(digits) >= MIN_DIGITS and frappe.get_meta(CUSTOMER).has_field("phone_digits"):
		by.append(["phone_digits", "like", f"%{digits}%"])
	rows = frappe.get_list(
		CUSTOMER,
		or_filters=by,
		fields=["name", "customer_name", "mobile_no", "email_id"],
		order_by="customer_name asc",
		limit=limit,
	)
	return [
		{
			"customer": row.name,
			"customer_name": row.customer_name,
			"kind": CUSTOMER,
			"match": " · ".join(part for part in (row.mobile_no, row.email_id) if part),
		}
		for row in rows
	]


def documents_matching(doctype: str, text: str, limit: int) -> list[dict]:
	if not frappe.has_permission(doctype, "read"):
		return []
	rows = frappe.get_list(
		doctype,
		filters={"name": ("like", f"%{text}%"), "customer": ("is", "set")},
		fields=["name", "customer"],
		order_by="modified desc",
		limit=limit,
	)
	return [
		{"customer": row.customer, "customer_name": None, "kind": doctype, "match": row.name} for row in rows
	]


def named(found: list[dict]) -> list[dict]:
	"""`found` without repeats, each with the customer's name when the caller may read Customer."""
	unique = list({(row["customer"], row["kind"], row["match"]): row for row in found}.values())
	if not unique or not frappe.has_permission(CUSTOMER, "read"):
		return [{**row, "customer_name": row["customer_name"] or row["customer"]} for row in unique]
	names = dict(
		frappe.get_list(
			CUSTOMER,
			filters={"name": ("in", list({row["customer"] for row in unique}))},
			fields=["name", "customer_name"],
			as_list=True,
		)
	)
	return [{**row, "customer_name": names.get(row["customer"]) or row["customer"]} for row in unique]
