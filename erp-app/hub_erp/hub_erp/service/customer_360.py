# License: MIT
"""The calls of the Customer 360 summary at the top of the Customer form (`public/js/customer.js`) and of the search box of the
Customer list (`public/js/customer_list.js`): `find(query)` picks the customers, `get(customer)` gives everything the summary
shows for one.

`get` starts from the summary of `customer_summary.summary_of`, so the coverage of
a unit and the list of open work have one source. It reads every open record, not the first few, since the
counts and the steps are only right when nothing is cut. It adds what only the summary needs:

- `machines`: each unit with its open case, claim and return, and the one next step the summary offers: "Make claim" for a
  unit with an open case and no claim, "Start RMA" for a unit with no open work at all.
- `now`: the counts of the "Right now" card.
- `orders`: the open Sales Orders.
- `chat_url`: the Conversation of the customer's latest case that has one.
- `history`: the Service History of the customer's units (`history.events_for`, so every source a company app adds
  shows too), the customer's cases that name no unit, and their returns, newest first.

Every part is read with the caller's own rights, as in the summary. A part the caller may not read is empty and named in
`hidden`; the summary then offers no step it cannot be sure of (a unit is not called idle when the cases are unreadable).
The summary never saves anything: a step opens a draft in its form (`claims.make_warranty_claim`, `rma.actions.make_rma`).
"""

import frappe
from frappe import _
from frappe.utils import cstr, getdate

from hub_erp.service import customer_summary, history
from hub_erp.service.history_sources import shorten
from hub_erp.service.types.history_event import HistoryEvent

CUSTOMER = customer_summary.CUSTOMER
SERIAL_NO = customer_summary.SERIAL_NO
ISSUE = customer_summary.ISSUE
WARRANTY_CLAIM = customer_summary.WARRANTY_CLAIM
RMA = customer_summary.RMA
SALES_ORDER = "Sales Order"
RMA_ITEM = "RMA Item"

ORDER_DONE = ("Completed", "Cancelled", "Closed")
DRAFT = "Draft"

# A long history is cut here, and so is how many units it reads, since a source asks the database once for each unit.
HISTORY_LIMIT = 40
HISTORY_UNITS = 25

MAKE_CLAIM = "make_claim"
START_RMA = "start_rma"

# The search takes at least this many letters; a phone number is searched by its digits from `MIN_DIGITS` on.
MIN_QUERY = 2
MIN_DIGITS = 4
# The picker shows `FIND_LIMIT` customers; the Customer list asks for more (`find(query, limit)`) so it does not cut a long list
# of matches, and `FIND_MAX` is the most a caller may ask for.
FIND_LIMIT = 10
FIND_MAX = 200
# The documents whose number a person may type to find the customer. Each has a `customer` field.
FOUND_BY_NUMBER = (SERIAL_NO, SALES_ORDER, "Delivery Note", "Sales Invoice", ISSUE, WARRANTY_CLAIM, RMA)


@frappe.whitelist()
def get(customer: str) -> dict:
	"""The summary of the customer (`customer_summary.summary_of`, every open record) with `machines`, `now`, `orders`, `chat_url` and `history`
	added. Raises what the summary raises: a caller who reads none of the customer's records is refused, and a
	customer that does not exist is not found."""
	summary = customer_summary.summary_of(customer, open_limit=0)
	hidden = summary["hidden"]
	summary["orders"] = orders_of(customer, hidden)
	summary["machines"] = machines_of(summary, rma_units_of(summary["rmas"]))
	summary["now"] = {
		"cases": sum(1 for issue in summary["issues"] if issue["open"]),
		"visits": len(summary["visits"]),
		"draft_rmas": sum(1 for rma in summary["rmas"] if rma["status"] == DRAFT),
		"orders": len(summary["orders"]),
	}
	summary["chat_url"] = chat_url_of(customer)
	summary["history"] = history_of(customer, summary["units"])
	return summary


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


def machines_of(summary: dict, rma_units: dict[str, list[str]]) -> list[dict]:
	"""Each unit of the summary with `case`, `claim` and `rma` (its open ones, or none) and `next`, the step the summary
	offers for it (`next_step`)."""
	cases = {}
	for issue in summary["issues"]:
		if issue["open"] and issue["serial_no"]:
			cases.setdefault(issue["serial_no"], issue)
	claims = {claim["serial_no"]: claim for claim in reversed(summary["claims"]) if claim["serial_no"]}
	rmas = {}
	for rma in summary["rmas"]:
		for serial_no in rma_units.get(rma["name"], []):
			rmas.setdefault(serial_no, rma)
	known = not {ISSUE, WARRANTY_CLAIM, RMA} & set(summary["hidden"])
	may_claim = frappe.has_permission(WARRANTY_CLAIM, "create")
	may_return = known and frappe.has_permission(RMA, "create")
	return [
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
		for unit in summary["units"]
	]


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


def history_of(customer: str, units: list[dict]) -> list[dict]:
	"""The latest `HISTORY_LIMIT` events of the customer, newest first. Each has `serial_no` when it belongs to a unit."""
	shown = [unit["serial_no"] for unit in units[:HISTORY_UNITS]]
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
		for event, serial_no in events[:HISTORY_LIMIT]
	]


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
def find(query: str, limit: int = FIND_LIMIT) -> list[dict]:
	"""The customers that a typed name, phone number, email, serial no or order number points at, as
	`{customer, customer_name, kind, match}`: `kind` says what was matched (Customer, Serial No, Sales Order, ...) and
	`match` is the text found. A customer comes once for each thing that points at it. Each DocType is read with the
	caller's rights, and one the caller may not read is skipped. At most `limit` rows come back (`FIND_LIMIT` when it is
	not a positive number, `FIND_MAX` at the most)."""
	text = cstr(query).strip()
	if len(text) < MIN_QUERY:
		return []
	limit = limit_of(limit)
	found = customers_matching(text, limit)
	for doctype in FOUND_BY_NUMBER:
		if len(found) >= limit:
			break
		found += documents_matching(doctype, text, limit)
	return named(found)[:limit]


def limit_of(asked) -> int:
	try:
		wanted = int(asked)
	except TypeError, ValueError:
		return FIND_LIMIT
	return min(wanted, FIND_MAX) if wanted > 0 else FIND_LIMIT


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
