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
A page has `rows` and `next_start`, the `start` of the next page (None on the last); a page of units has their `total` too.

- `machines_page`: each unit (Item Code, then Serial No) with its coverage, its open case, claim and return, and the one
  next step the summary offers: "Make claim" for a unit with an open case and no claim, "Start RMA" for a unit with no open work
  at all. Only the units of the page are asked about their work, not the customer's whole list.
- `history_page`: the events of all the customer's units, the customer's cases that name no unit, and their returns, newest
  first, each page read at the database from where the last ended (`customer_history.py`).

Every part is read with the caller's own rights, as in the summary. A part the caller may not read is empty and named in
`hidden`; the summary then offers no step it cannot be sure of (a unit is not called idle when the cases are unreadable).
The summary never saves anything: a step opens a draft in its form (`claims.make_warranty_claim`, `rma.actions.make_rma`).
"""

import re

import frappe
from frappe.utils import cint, cstr, global_search

from hub_erp.service import customer_history, customer_summary
from hub_erp.service.desk.search import NATIONAL_NUMBER_LENGTH

CUSTOMER = customer_summary.CUSTOMER
SERIAL_NO = customer_summary.SERIAL_NO
ISSUE = customer_summary.ISSUE
WARRANTY_CLAIM = customer_summary.WARRANTY_CLAIM
RMA = customer_summary.RMA
TASK = customer_summary.TASK
SALES_ORDER = "Sales Order"
CONTACT = "Contact"
RMA_ITEM = "RMA Item"

ORDER_DONE = ("Completed", "Cancelled", "Closed")
DRAFT = "Draft"

# A list is read this many rows at a time, and a caller can ask for fewer or at most `PAGE_MAX`.
PAGE_LENGTH = 20
PAGE_MAX = 100

MAKE_CLAIM = "make_claim"
START_RMA = "start_rma"

# The search takes at least this many letters; a phone number is searched by its digits from `MIN_DIGITS` on. From `NATIONAL_NUMBER_LENGTH`
# digits on it is a whole number, which Global Search's index finds as one word, and fast, in the numbers of Customers and of Contacts.
MIN_QUERY = 2
MIN_DIGITS = 4
# The most rows the search gives: enough that the Customer list does not cut a long list of matches.
FIND_LIMIT = 200
# The shortest word Global Search's FULLTEXT index holds on MariaDB (`ft_min_word_len`); a shorter word is checked on the values.
INDEXED_WORD = 4
# The documents whose number a person may type, from its start, to find the customer. Each has a `customer` field.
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
def history_page(customer: str, start: str | int | None = None, page_length: int = PAGE_LENGTH) -> dict:
	"""The page of the customer's history after `start` (the `next_start` of the page before; none for the first), newest
	first, as `{rows, next_start}` (`customer_history.page`). Each row has `serial_no` when it belongs to a unit."""
	customer_summary.check_customer(customer)

	return customer_history.page(customer, start, length_of(page_length))


def page_bounds(start, page_length) -> tuple[int, int]:
	"""The `start` and the length of a page as the caller asked for them: a start below 0 is 0 (see `length_of`)."""
	return max(cint(start), 0), length_of(page_length)


def length_of(page_length) -> int:
	"""The length of a page as the caller asked for it: a length below 1 is the usual one, and none is above `PAGE_MAX`."""
	length = cint(page_length)

	return min(length if length >= 1 else PAGE_LENGTH, PAGE_MAX)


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


@frappe.whitelist()
def find(query: str) -> list[dict]:
	"""The customers that a typed name, phone number, email, serial no or order number points at, as
	`{customer, customer_name, kind, match}`: `kind` says what was matched (Customer, Serial No, Sales Order, ...) and
	`match` is the text found. A customer comes once for each thing that points at it. Each DocType is read with the
	caller's rights, and one the caller may not read is skipped. Each part reads an index: a customer's id and a serial no or document
	number from their start (`like 'text%'`), the words of a customer's name and email through Global Search, a part of a number by
	`phone_digits`, and a whole phone number (ten digits or more) through Global Search in the numbers of Customers and Contacts, a
	Contact hit being the Customers that link to it (kind `Contact`); when the index has none yet, a whole number is matched at
	the start of a stored number in `phone_digits`. At most `FIND_LIMIT` rows come back."""
	text = cstr(query).strip()
	if len(text) < MIN_QUERY:
		return []
	found = customers_matching(text, FIND_LIMIT)
	for by_index in (customers_by_words, customers_by_number):
		if len(found) < FIND_LIMIT:
			found += by_index(text, FIND_LIMIT - len(found))
	for doctype in FOUND_BY_NUMBER:
		if len(found) >= FIND_LIMIT:
			break
		found += documents_matching(doctype, text, FIND_LIMIT)
	return named(found)[:FIND_LIMIT]


def customers_matching(text: str, limit: int) -> list[dict]:
	"""The customers whose id starts with `text`, or whose number has these digits (a part of a number, from `MIN_DIGITS` to
	`NATIONAL_NUMBER_LENGTH` - 1 digits; `like` on `phone_digits`). The id is read by its index: `name like 'text%'`."""
	if not frappe.has_permission(CUSTOMER, "read"):
		return []
	by = [["name", "like", f"{text}%"]]
	digits = digits_of(text)
	if MIN_DIGITS <= len(digits) < NATIONAL_NUMBER_LENGTH and frappe.get_meta(CUSTOMER).has_field(
		"phone_digits"
	):
		by.append(["phone_digits", "like", f"%{digits}%"])
	rows = frappe.get_list(
		CUSTOMER,
		or_filters=by,
		fields=["name", "customer_name", "mobile_no", "email_id"],
		order_by="name asc",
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


def words_of(text: str) -> list[str]:
	return re.findall(r"\w+", text.lower())


def customers_by_words(text: str, limit: int) -> list[dict]:
	"""The customers with every word of `text` at the start of a word of one of their values in Global Search (customer name,
	alias, tax id, mobile no, email and the rest), as `customer_name`, `email_id` and the rest are in Frappe's FULLTEXT index
	and not read by `like`. The index is asked for every word it holds (`INDEXED_WORD` letters or more) as a word start, all
	required (`+jane* +gmail*`), so a common word does not fill the rows before the customer typed is reached. The longest word
	is also asked alone, and its hits are added, as a word that MyISAM does not index (a stopword) fails the query that requires
	it. Every word is checked here on the values, without the `Label : ` that Global Search puts in front of each. The hits are kept only
	when the caller may read them. Text with no letter is a number, which `customers_matching` and `customers_by_number` search."""
	words = words_of(text)
	if not any(char.isalpha() for char in text) or not frappe.has_permission(CUSTOMER, "read"):
		return []
	asked = [word for word in words if len(word) >= INDEXED_WORD] or [max(words, key=len)]

	# MyISAM leaves its stopwords ("best", "next", "well", ...) out of the index, so a customer with one of them in its name fails the
	# query that requires every word, even when another customer passes it. The longest word alone finds it, and the check below does the rest.
	hits = {}
	for terms in dict.fromkeys([tuple(asked), (max(asked, key=len),)]):
		for hit in frappe.db.sql(
			"""select name, content from `__global_search`
			where doctype = %s and match(content) against (%s in boolean mode)
			limit %s""",
			(CUSTOMER, " ".join(f"+{word}*" for word in terms), limit),
			as_dict=True,
		):
			hits.setdefault(hit["name"], hit)
	if not hits:
		return []
	readable = {
		row.name
		for row in frappe.get_list(
			CUSTOMER, filters={"name": ("in", list(hits))}, fields=["name"], limit=0
		)
	}

	found = []
	for hit in hits.values():
		values = [part.split(" : ", 1)[-1].strip() for part in (hit["content"] or "").split("|||")]
		having = [value for value in values if starts_every_word(value, words)]
		if having and hit["name"] in readable:
			found.append(
				{"customer": hit["name"], "customer_name": None, "kind": CUSTOMER, "match": having[0]}
			)
	return found[:limit]


def starts_every_word(content: str, words: list[str]) -> bool:
	"""True when each of `words` is the start of a word of `content`."""
	in_content = words_of(content)
	return all(any(word.startswith(start) for word in in_content) for start in words)


def digits_of(text: str) -> str:
	"""The digits of `text`, and the last `NATIONAL_NUMBER_LENGTH` of them when there are more: the form in which `phone_digits`
	holds every number (service/desk/search.py)."""
	return "".join(char for char in text if char.isdigit())[-NATIONAL_NUMBER_LENGTH:]


def customers_by_number(text: str, limit: int) -> list[dict]:
	"""The customers of a whole phone number: the Customers and the Contacts that hold it in `phone_digits`, found as one word in
	Frappe's Global Search index (`frappe.utils.global_search.search`, which reads each DocType and document with the caller's
	rights), and for each Contact the Customers that link to it. The index is filled up to 15 minutes after a save, so when it
	gives no customer, the number is looked for at the start of any number in `phone_digits` (`customers_by_number_start`).
	A Customer the caller may not read is left out."""
	digits = digits_of(text)
	if len(digits) < NATIONAL_NUMBER_LENGTH or not frappe.has_permission(CUSTOMER, "read"):
		return []
	if not frappe.get_meta(CUSTOMER).has_field("phone_digits"):
		return []

	found = [
		{"customer": hit["name"], "customer_name": None, "kind": CUSTOMER, "match": digits}
		for hit in global_search.search(digits, limit=limit, doctype=CUSTOMER)
	]
	contacts = [hit["name"] for hit in global_search.search(digits, limit=limit, doctype=CONTACT)]
	found += customers_of_contacts(contacts)
	if not found:
		found = customers_by_number_start(text, limit)
	return found[:limit]


def customers_by_number_start(text: str, limit: int) -> list[dict]:
	"""The Customers and the Contacts with a number in `phone_digits` that starts with the digits of `text`, typed whole or as
	their last `NATIONAL_NUMBER_LENGTH`. `phone_digits` holds the numbers joined by spaces, so a number starts the field or
	follows a space. Each is read with the caller's rights, and a Contact gives the Customers that link to it."""
	digits = digits_of(text)
	by = [
		["phone_digits", "like", pattern]
		for form in dict.fromkeys(("".join(char for char in text if char.isdigit()), digits))
		for pattern in (f"{form}%", f"% {form}%")
	]

	found = [
		{"customer": row.name, "customer_name": None, "kind": CUSTOMER, "match": digits}
		for row in frappe.get_list(CUSTOMER, or_filters=by, fields=["name"], limit=limit)
	]
	if frappe.has_permission(CONTACT, "read"):
		contacts = frappe.get_list(CONTACT, or_filters=by, fields=["name"], limit=limit)
		found += customers_of_contacts([row.name for row in contacts])
	return found


def customers_of_contacts(contacts: list[str]) -> list[dict]:
	"""The Customers that link to each of `contacts` (Dynamic Link, `link_doctype` Customer) and that the caller may read."""
	if not contacts:
		return []
	links = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": CONTACT, "parent": ("in", contacts), "link_doctype": CUSTOMER},
		fields=["parent", "link_name"],
	)
	readable = {
		row.name
		for row in frappe.get_list(
			CUSTOMER, filters={"name": ("in", list({link.link_name for link in links}))}, fields=["name"]
		)
	}

	return [
		{"customer": link.link_name, "customer_name": None, "kind": CONTACT, "match": link.parent}
		for link in links
		if link.link_name in readable
	]


def documents_matching(doctype: str, text: str, limit: int) -> list[dict]:
	if not frappe.has_permission(doctype, "read"):
		return []
	rows = frappe.get_list(
		doctype,
		filters={"name": ("like", f"{text}%"), "customer": ("is", "set")},
		fields=["name", "customer"],
		order_by="name asc",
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
