# License: MIT

import re
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import Condition, QueryBuilder, Row, full_text_match, holds_filter
from hub_erp.service import customer_360 as module

F85 = "F85-JA-0001"
E35 = "E35-JA-0007"
TT8 = "TT8-JA-0003"
JANE = "Jane Alvarez"


def unit(serial_no):
	return {"serial_no": serial_no, "item_code": serial_no.split("-")[0]}


def issue(name, serial_no):
	return {"name": name, "serial_no": serial_no, "status": "Open"}


def answer_for(lists, doctype, kwargs):
	"""What `frappe.get_list` answers: `lists[doctype]`, less the rows that fail a sub-query in the call's filters. When that
	is a function, what it answers for the call's keyword arguments. A list of names and ids asked with `as_list` is
	`lists[doctype + " names"]`."""
	answer = lists.get(f"{doctype} names" if kwargs.get("as_list") else doctype, [])
	rows = answer(kwargs) if callable(answer) else answer
	conditions = [
		each for each in kwargs.get("filters") or [] if isinstance(each, Condition) and each.subquery
	]
	if conditions and not kwargs.get("as_list"):
		# The rows a test lists are the table's rows that pass the plain filters; the database also runs the sub-queries.
		return [row for row in rows if all(each.holds(row) for each in conditions)]

	return rows


def listed_in(kwargs, fieldname):
	"""The values the call asked for with `[fieldname, "in", values]`, or None."""
	asked = kwargs.get("filters", {}).get(fieldname)
	return asked[1] if isinstance(asked, tuple) and asked[0] == "in" else None


@pytest.fixture
def site():
	"""A site where the caller may do everything; a test names the DocTypes it may not read in `site.denied`, or create
	in `site.no_create`, what each DocType lists in `site.lists`, the customer's units in `site.units` (in the order of the
	Machines card) and the counts the database gives in `site.counts`."""
	denied, no_create, lists, counts, units = set(), set(), {}, {}, [unit(F85), unit(E35)]
	index = []
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(engine, "frappe", frappe),
		mock.patch.object(engine, "Match", full_text_match),
		mock.patch.object(module, "global_search") as global_search,
		mock.patch.object(module, "home_region", return_value="US"),
		mock.patch.object(module, "customer_summary") as customer_summary,
		mock.patch.object(module, "cstr", side_effect=lambda value: "" if value is None else str(value)),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value)),
	):
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None: (
			doctype not in (no_create if ptype == "create" else denied)
		)
		frappe.get_list.side_effect = lambda doctype, **kwargs: answer_for(lists, doctype, kwargs)
		frappe.get_all.return_value = []
		global_search.search.side_effect = lambda text, start=0, limit=20, doctype="": whole_word_hits(
			index, text, limit, doctype, denied
		)
		frappe.db.sql.side_effect = lambda query, values, as_dict=False: stored_contents(index, *values)
		frappe.qb = QueryBuilder(lambda table: index if table == "__global_search" else [])
		customer_summary.contact_of.return_value = {"name": JANE}
		customer_summary.count_of.side_effect = lambda doctype, filters: counts.get(doctype, len(units))
		customer_summary.units_of.side_effect = lambda customer, hidden, limit, start: (
			hidden.append("Serial No") or [] if "Serial No" in denied else units[start : start + limit]
		)
		customer_summary.CUSTOMER = "Customer"
		customer_summary.SERIAL_NO = "Serial No"
		customer_summary.ISSUE = "Issue"
		customer_summary.WARRANTY_CLAIM = "Warranty Claim"
		customer_summary.RMA = "RMA"
		customer_summary.TASK = "Task"
		customer_summary.ISSUE_DONE = ("Resolved", "Closed")
		customer_summary.CLAIM_DONE = ("Closed", "Cancelled")
		customer_summary.RMA_DONE = ("Completed", "Cancelled")
		customer_summary.TASK_DONE = ("Completed", "Cancelled")
		yield SimpleNamespace(
			frappe=frappe,
			customer_summary=customer_summary,
			denied=denied,
			no_create=no_create,
			lists=lists,
			counts=counts,
			units=units,
			index=index,
			global_search=global_search,
		)


def whole_word_hits(index, text, limit, doctype, denied):
	"""What the framework's `global_search.search` answers: the documents of `doctype` (and of no DocType the caller may not read)
	whose content, the values of its fields joined by " ||| ", has a word that starts with `text`: the framework asks the FULLTEXT index
	for `+text*` in boolean mode."""
	if doctype in denied:
		return []
	return [
		{"doctype": hit["doctype"], "name": hit["name"], "content": hit["content"]}
		for hit in index
		if hit["doctype"] == doctype
		and any(word.startswith(text.lower()) for word in re.split(r"\W+", hit["content"].lower()))
	][:limit]


def stored_contents(index, doctype, names):
	"""What MariaDB answers to `select name, content from __global_search where doctype = %s and name in %s`."""
	return [
		{"name": hit["name"], "content": hit["content"]}
		for hit in index
		if hit["doctype"] == doctype and hit["name"] in names
	]


def rows_of(page):
	return [row["serial_no"] for row in page["rows"]]


# --- the pages of units ----------------------------------------------------------------------------------------------


def test_the_units_come_a_page_at_a_time_in_order_and_each_page_names_where_the_next_starts(site):
	site.units[:] = [unit(f"U-{n}") for n in range(5)]
	first = module.machines_page(JANE, 0, 2)
	second = module.machines_page(JANE, first["next_start"], 2)
	last = module.machines_page(JANE, second["next_start"], 2)
	assert [rows_of(page) for page in (first, second, last)] == [["U-0", "U-1"], ["U-2", "U-3"], ["U-4"]]
	assert [page["next_start"] for page in (first, second, last)] == [2, 4, None]
	assert {page["total"] for page in (first, second, last)} == {5}


def test_a_page_that_ends_exactly_at_the_last_unit_has_no_next_page(site):
	site.units[:] = [unit(f"U-{n}") for n in range(4)]
	assert module.machines_page(JANE, 2, 2)["next_start"] is None


def test_a_start_past_the_last_unit_is_an_empty_last_page(site):
	assert module.machines_page(JANE, 50, 2) == {"rows": [], "total": 2, "next_start": None}


def test_a_page_is_the_usual_length_when_none_is_asked_and_never_longer_than_the_most(site):
	site.units[:] = [unit(f"U-{n}") for n in range(module.PAGE_MAX + 30)]
	assert len(module.machines_page(JANE)["rows"]) == module.PAGE_LENGTH
	assert len(module.machines_page(JANE, 0, 0)["rows"]) == module.PAGE_LENGTH
	assert len(module.machines_page(JANE, 0, 10_000)["rows"]) == module.PAGE_MAX
	assert rows_of(module.machines_page(JANE, -5, 1)) == ["U-0"]


def test_the_page_of_a_caller_who_may_not_read_serial_nos_is_empty_and_the_summary_says_so(site):
	site.denied.add("Serial No")
	assert module.machines_page(JANE) == {"rows": [], "total": 0, "next_start": None}
	assert "Serial No" in module.get(JANE)["hidden"]


def test_the_first_paint_has_the_first_page_of_units_and_all_of_their_count(site):
	site.units[:] = [unit(f"U-{n}") for n in range(30)]
	summary = module.get(JANE)
	assert summary["machines"] == module.machines_page(JANE)
	assert (len(summary["machines"]["rows"]), summary["machines"]["total"]) == (module.PAGE_LENGTH, 30)


# --- the step a unit gets --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
	("case", "claim", "rma", "expected"),
	[
		(None, None, None, {"action": "start_rma"}),
		({"name": "ISS-1"}, None, None, {"action": "make_claim", "issue": "ISS-1"}),
		({"name": "ISS-1"}, {"name": "WC-1"}, None, None),
		(None, {"name": "WC-1"}, None, None),
		({"name": "ISS-1"}, None, {"name": "RMA-1"}, None),
		(None, None, {"name": "RMA-1"}, None),
	],
)
def test_a_unit_gets_the_one_step_its_open_work_leaves(case, claim, rma, expected):
	assert module.next_step(case, claim, rma, may_claim=True, may_return=True) == expected


def test_a_step_the_caller_may_not_take_is_not_offered():
	assert module.next_step({"name": "ISS-1"}, None, None, may_claim=False, may_return=True) is None
	assert module.next_step(None, None, None, may_claim=True, may_return=False) is None


def machine(page, serial_no):
	return next(row for row in page["rows"] if row["serial_no"] == serial_no)


def open_issues(site, *issues):
	"""The open cases of the units the call asks about."""
	site.lists["Issue"] = lambda kwargs: [
		row for row in issues if row["serial_no"] in (listed_in(kwargs, "serial_no") or ())
	]


def test_a_unit_with_an_open_case_gets_make_claim_from_that_case_and_an_idle_one_start_rma(site):
	open_issues(site, issue("ISS-1", F85))
	page = module.machines_page(JANE)
	assert machine(page, F85)["case"]["name"] == "ISS-1"
	assert machine(page, F85)["next"] == {"action": "make_claim", "issue": "ISS-1"}
	assert machine(page, E35)["next"] == {"action": "start_rma"}


def test_the_latest_of_two_open_cases_on_a_unit_is_its_case(site):
	open_issues(site, issue("ISS-NEW", F85), issue("ISS-OLD", F85))
	assert machine(module.machines_page(JANE), F85)["case"]["name"] == "ISS-NEW"


def test_open_work_is_asked_for_the_units_of_the_page_only(site):
	site.units[:] = [unit(F85), unit(E35), unit(TT8)]
	open_issues(site)
	module.machines_page(JANE, 1, 2)
	asked = next(call for call in site.frappe.get_list.call_args_list if call.args[0] == "Issue")
	assert asked.kwargs["filters"]["serial_no"] == ("in", [E35, TT8])


def test_a_unit_with_an_open_claim_has_it_and_no_step(site):
	open_issues(site, issue("ISS-1", F85))
	site.lists["Warranty Claim"] = lambda kwargs: [
		{"name": "WC-1", "serial_no": F85, "issue": "ISS-1", "status": "Open"}
	]
	row = machine(module.machines_page(JANE), F85)
	assert (row["claim"]["name"], row["next"]) == ("WC-1", None)


def test_a_unit_on_the_line_of_an_open_return_has_it_and_no_step(site):
	site.lists["RMA"] = [{"name": "RMA-1", "status": "Draft", "issue": None}]
	site.frappe.get_all.return_value = [SimpleNamespace(parent="RMA-1", serial_no=E35)]
	page = module.machines_page(JANE)
	row = machine(page, E35)
	assert (row["rma"]["name"], row["next"]) == ("RMA-1", None)
	assert machine(page, F85)["rma"] is None


def test_the_lines_of_the_returns_are_asked_for_the_units_of_the_page(site):
	module.machines_page(JANE)
	assert site.frappe.get_all.call_args.kwargs["filters"]["serial_no"] == ("in", [F85, E35])


def test_a_unit_is_not_called_idle_when_the_caller_cannot_read_the_work_that_would_say_so(site):
	site.denied.add("Issue")
	assert [row["next"] for row in module.machines_page(JANE)["rows"]] == [None, None]


def test_no_step_is_offered_to_a_caller_who_may_not_create_what_it_opens(site):
	site.no_create.update({"Warranty Claim", "RMA"})
	open_issues(site, issue("ISS-1", F85))
	assert [row["next"] for row in module.machines_page(JANE)["rows"]] == [None, None]


# --- the rest of the page --------------------------------------------------------------------------------------------


def test_right_now_counts_the_open_cases_the_visits_the_draft_returns_and_the_open_orders(site):
	site.counts.update({"Issue": 2, "Task": 1, "RMA": 1})
	site.lists["Sales Order"] = [{"name": "SO-1"}, {"name": "SO-2"}]
	assert module.get(JANE)["now"] == {"cases": 2, "visits": 1, "draft_rmas": 1, "orders": 2}


def test_a_count_of_what_the_caller_may_not_read_is_zero_and_named_in_hidden(site):
	site.counts.update({"Issue": 2, "Task": 1, "RMA": 1})
	site.denied.update({"Issue", "RMA"})
	result = module.get(JANE)
	assert (result["now"]["cases"], result["now"]["draft_rmas"], result["now"]["visits"]) == (0, 0, 1)
	assert {"Issue", "RMA"} <= set(result["hidden"])


def test_orders_are_the_sales_orders_that_are_not_finished(site):
	module.get(JANE)
	order_call = next(call for call in site.frappe.get_list.call_args_list if call.args[0] == "Sales Order")
	assert order_call.kwargs["filters"] == {
		"customer": JANE,
		"status": ("not in", ("Completed", "Cancelled", "Closed")),
	}


def test_orders_the_caller_may_not_read_are_empty_and_named_in_hidden(site):
	site.denied.add("Sales Order")
	result = module.get(JANE)
	assert (result["orders"], result["now"]["orders"]) == ([], 0)
	assert "Sales Order" in result["hidden"]


def test_the_chat_is_the_conversation_of_the_latest_case_that_has_one(site):
	site.lists["Issue"] = lambda kwargs: (
		[SimpleNamespace(conversation_url="https://chat.example.com/c/42")]
		if "conversation_url" in kwargs["filters"]
		else []
	)
	assert module.get(JANE)["chat_url"] == "https://chat.example.com/c/42"


def test_there_is_no_chat_when_no_case_has_a_conversation_or_the_cases_are_unreadable(site):
	assert module.get(JANE)["chat_url"] is None
	site.lists["Issue"] = [SimpleNamespace(conversation_url="https://chat.example.com/c/42")]
	site.denied.add("Issue")
	assert module.get(JANE)["chat_url"] is None


# --- the search ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("query", ["", " ", "J", None])
def test_a_search_too_short_finds_nothing_and_asks_nothing(site, query):
	assert module.find(query) == []
	site.frappe.get_list.assert_not_called()


def customer_row(name="Jane Alvarez", mobile="+1 512 555 0142", email="jane@example.com"):
	return Row(name=name, customer_name=name, mobile_no=mobile, email_id=email)


def test_a_customer_is_found_by_the_start_of_its_id_and_shows_its_phone_and_email(site):
	site.lists["Customer"] = [customer_row()]
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"]]
	[found] = module.find("jane")
	assert found == {
		"customer": "Jane Alvarez",
		"customer_name": "Jane Alvarez",
		"kind": "Customer",
		"match": "+1 512 555 0142 · jane@example.com",
	}


def test_a_serial_no_or_an_order_number_finds_the_owner(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Serial No"] = [Row(name=F85, customer="Jane Alvarez")]
	site.lists["Sales Order"] = [Row(name="SAL-ORD-2026-00007", customer="Peak Fitness Gym")]
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"], ["Peak Fitness Gym", "Peak"]]
	assert [(row["customer_name"], row["kind"], row["match"]) for row in module.find("2026")] == [
		("Jane Alvarez", "Serial No", F85),
		("Peak", "Sales Order", "SAL-ORD-2026-00007"),
	]


def test_the_same_customer_is_listed_once_for_each_thing_that_points_at_it(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Serial No"] = [Row(name=F85, customer="Jane Alvarez")] * 2
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"]]
	assert [row["match"] for row in module.find("F85")] == [F85]


def test_a_doctype_the_caller_may_not_read_is_skipped_and_the_customers_name_falls_back_to_its_id(site):
	site.denied.update({"Customer", "Sales Order"})
	site.lists["Serial No"] = [Row(name=F85, customer="CUST-0001")]
	assert [(row["customer_name"], row["kind"]) for row in module.find("F85")] == [("CUST-0001", "Serial No")]
	asked = [call.args[0] for call in site.frappe.get_list.call_args_list]
	assert "Customer" not in asked and "Sales Order" not in asked


def test_a_search_stops_asking_once_it_has_enough_customers(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Customer"] = [customer_row(f"Customer {n}") for n in range(module.FIND_LIMIT)]
	site.lists["Customer names"] = [[f"Customer {n}", f"Customer {n}"] for n in range(module.FIND_LIMIT)]
	assert len(module.find("Customer")) == module.FIND_LIMIT
	assert [call.args[0] for call in site.frappe.get_list.call_args_list] == ["Customer", "Customer"]


def test_a_search_gives_at_most_two_hundred_customers(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	rows = [customer_row(f"Customer {n}") for n in range(205)]
	site.lists["Customer"] = rows
	site.lists["Customer names"] = [[row.name, row.name] for row in rows]

	assert len(module.find("Customer")) == 200


# --- the search by a phone number ------------------------------------------------------------------------------------

PEAK = "Peak Fitness Gym"
HARBOR = "Harbor Gym"


def like(value, pattern):
	"""SQL `like` on `value`: `%` is any text."""
	return re.fullmatch(".*".join(re.escape(part) for part in pattern.split("%")), value or "") is not None


def name_asked(kwargs):
	"""The `(operator, value)` the call asked of `name`, from a filter dict or from filter rows."""
	filters = kwargs["filters"]
	if isinstance(filters, dict):
		return filters["name"]
	[asked] = [(operator, value) for _doctype, field, operator, value in filters if field == "name"]
	return asked


def passes(row, kwargs):
	"""True when `row` holds every filter of the call: filter rows, and the query builder's conditions the engine adds."""
	return all(holds_filter(row, each) for each in engine.as_filter_list("Customer", kwargs["filters"]))


def readable_customers(names, hidden):
	"""What `frappe.get_list` answers to a Customer read by the engine: the customers it holds that hold the call's filters
	and that the caller may read."""

	def rows(kwargs):
		held = (Row(name=name, customer_name=name, mobile_no=None, email_id=None) for name in names)
		return [row for row in held if row["name"] not in hidden and passes(row, kwargs)]

	return rows


@pytest.fixture
def numbers(site):
	"""A site in the United States where every number is stored in the one form `phone/hook.py` writes (`+1-5125550142`), in
	the phone rows of a Contact. Global Search's index holds the `Label : value` of each flagged field of a record saved before
	its last sync (`saved`), a Contact's rows among them; a record saved since (`synced=False`) is not in it yet."""
	customers, contacts, links, rows, hidden = {}, {}, [], [], set()

	def saved(doctype, name, numbers=(), synced=True, customers_of=()):
		if doctype == "Customer":
			customers[name] = {}
			content = f"Customer Name : {name}" + "".join(f" ||| Mobile No : {number}" for number in numbers)
		else:
			contacts[name] = {}
			rows.extend((name, number) for number in numbers)
			content = f"First Name : {name}" + "".join(f" ||| Phone : {number}" for number in numbers)
		links.extend((name, "Customer", customer) for customer in customers_of)
		if synced:
			site.index.append({"doctype": doctype, "name": name, "content": content})

	# Peak's primary contact has the mobile +1 303 555 0100, which Peak holds too (the ERP copies it into the Customer).
	saved("Customer", PEAK, ["+1-3035550100"])
	saved("Customer", HARBOR)
	saved("Contact", "Peak Desk", ["+1-3035550100"], customers_of=[PEAK])
	# A contact of Peak that is not its primary contact, with mobile +1 512 555 0142.
	saved("Contact", "Sam Lee", ["+1-5125550142"], customers_of=[PEAK])
	# A contact with two numbers in its phone table; the second is +1 720 555 0123.
	saved("Contact", "Dana Ortiz", ["+1-5125550199", "+1-7205550123"], customers_of=[HARBOR])
	# A contact of two customers, with mobile +44 7911 123456.
	saved("Contact", "Pat Kim", ["+44-7911123456"], customers_of=[PEAK, HARBOR])
	# A contact with an extension: +1 415 555 0111 ext 204.
	saved("Contact", "Front Desk", ["+1-4155550111,204"], customers_of=[HARBOR])
	# A contact of a supplier only.
	saved("Contact", "Lee Supplies", ["+1-6175550123"])
	links.append(("Lee Supplies", "Supplier", "Acme Parts"))

	def get_all(doctype, **kwargs):
		if doctype == "Contact Phone":
			assert kwargs["filters"] == {"parenttype": "Contact"}
			return [
				SimpleNamespace(parent=parent)
				for parent, phone in rows
				if any(
					like(phone, asked) if op == "like" else phone == asked
					for _field, op, asked in kwargs["or_filters"]
				)
			]
		filters = kwargs["filters"]
		return [
			SimpleNamespace(parent=parent, link_name=name)
			for parent, link_doctype, name in links
			if filters["parenttype"] == "Contact"
			and parent in filters["parent"][1]
			and link_doctype == filters["link_doctype"]
		]

	def contact_rows(kwargs):
		return [SimpleNamespace(name=name) for name in name_asked(kwargs)[1] if name in contacts]

	site.frappe.get_all.side_effect = get_all
	site.lists["Customer"] = readable_customers(customers, hidden)
	site.lists["Contact"] = contact_rows
	site.lists["Customer names"] = lambda kwargs: [[name, name] for name in customers]
	site.hidden_customers = hidden
	site.saved = saved
	return site


def customers_found(query):
	return sorted({row["customer"] for row in module.find(query)})


@pytest.mark.parametrize(
	"typed", ["+15125550142", "(512) 555-0142", "512.555.0142", "5125550142", "1 512 555 0142"]
)
def test_a_whole_number_typed_any_way_finds_the_customer_of_a_contact_that_is_not_its_primary_contact(
	numbers, typed
):
	assert customers_found(typed) == [PEAK]
	[row] = module.find(typed)
	assert (row["customer_name"], row["kind"], row["match"]) == (PEAK, "Contact", "Sam Lee")


def test_a_whole_number_is_an_exact_match_on_the_phone_rows_and_never_asks_global_search(numbers):
	module.find("(512) 555-0142")
	[asked] = [call for call in numbers.frappe.get_all.call_args_list if call.args[0] == "Contact Phone"]
	assert asked.kwargs["or_filters"] == [
		["phone", "=", "+1-5125550142"],
		["phone", "like", "+1-5125550142,%"],
	]
	numbers.global_search.search.assert_not_called()


def test_a_number_that_is_the_second_row_of_a_contact_is_found(numbers):
	assert customers_found("(720) 555-0123") == [HARBOR]


def test_a_local_number_of_another_country_typed_without_its_code_is_not_read_as_a_number_of_the_site(
	numbers,
):
	assert customers_found("07911 123456") == []


def test_a_number_without_an_extension_finds_the_contact_that_has_one(numbers):
	assert customers_found("415-555-0111") == [HARBOR]


def test_a_number_with_an_extension_that_no_contact_has_finds_nothing(numbers):
	assert customers_found("415-555-0111 x999") == []


def test_a_contact_of_two_customers_finds_both(numbers):
	assert customers_found("+447911123456") == [HARBOR, PEAK]


def test_the_start_of_a_number_finds_the_customers_and_contacts_that_hold_a_number_with_it(numbers):
	assert customers_found("512555") == [HARBOR, PEAK]
	assert {
		(call.args[0], call.kwargs["doctype"]) for call in numbers.global_search.search.call_args_list
	} == {
		("512555", "Customer"),
		("512555", "Contact"),
	}


def test_the_start_of_a_number_typed_with_spaces_is_read_by_its_digits(numbers):
	assert customers_found("(303) 555") == [PEAK]


def test_the_start_of_a_number_finds_the_customer_that_holds_it_without_a_contact(numbers):
	numbers.saved("Customer", "Mesa Gym", ["+1-4155550111"])
	[row] = [row for row in module.find("4155550") if row["kind"] == "Customer"]
	assert row["customer"] == "Mesa Gym"


@pytest.mark.parametrize("query", ["5550", "0142", "555-0142"])
def test_the_middle_and_the_end_of_a_number_find_nothing(numbers, query):
	assert customers_found(query) == []


@pytest.mark.parametrize("query", ["F85", "123", "ab12345", "jane 5125550142"])
def test_few_digits_or_a_number_with_letters_is_not_searched_as_a_phone(numbers, query):
	module.customers_by_phone(query, module.FIND_LIMIT)
	numbers.global_search.search.assert_not_called()
	assert not [call for call in numbers.frappe.get_all.call_args_list if call.args[0] == "Contact Phone"]


def test_a_customer_saved_since_the_last_index_sync_is_found_by_the_contact_row_at_once(numbers):
	numbers.saved("Contact", "Rio Park", ["+1-4155550111"], synced=False, customers_of=[HARBOR])
	[row] = [row for row in module.find("+1 415 555 0111") if row["match"] == "Rio Park"]
	assert (row["customer"], row["kind"]) == (HARBOR, "Contact")


def test_a_contact_of_a_supplier_only_finds_no_customer(numbers):
	assert customers_found("(617) 555-0123") == []


def test_a_customer_the_caller_may_not_read_is_not_found_through_its_contact(numbers):
	numbers.hidden_customers.add(PEAK)
	assert customers_found("+15125550142") == []
	assert customers_found("+447911123456") == [HARBOR]


def test_a_caller_who_may_not_read_contacts_finds_no_customer_by_a_contacts_number(numbers):
	numbers.denied.add("Contact")
	assert customers_found("+15125550142") == []


def test_a_caller_who_may_not_read_customers_finds_nothing_by_a_number(numbers):
	numbers.denied.add("Customer")
	assert customers_found("+15125550142") == []


# --- the search by the start of a name, and by the words of a customer ---------------------------------------------------


def prefix_lists(site, doctype, names):
	"""`site.lists[doctype]`: the units or documents of `names`, each with an owner, as the database reads `name like 'text%'`."""

	def rows(kwargs):
		held = (Row(name=name, customer=owner) for name, owner in names)
		return [row for row in held if passes(row, kwargs)]

	site.lists[doctype] = rows


def test_a_serial_no_is_found_from_the_start_of_its_number_in_the_order_of_its_primary_key(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	prefix_lists(site, "Serial No", [(F85, "Jane Alvarez"), (E35, "Peak Fitness Gym")])
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"]]
	assert [(row["customer"], row["match"]) for row in module.find("F85")] == [("Jane Alvarez", F85)]
	asked = [call for call in site.frappe.get_list.call_args_list if call.args[0] == "Serial No"]
	assert asked[0].kwargs["order_by"] == "name asc"


def test_the_middle_of_a_serial_no_no_longer_finds_it(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	prefix_lists(site, "Serial No", [(F85, "Jane Alvarez")])
	assert module.find("85-JA") == []


GMAIL_CUSTOMERS = 250


def customer_content(name, *fields):
	"""The content of a Customer in Global Search: `Label : value` of each field, joined by " ||| "."""
	return " ||| ".join([f"Customer Name : {name}", *fields])


@pytest.fixture
def named_customers(site):
	"""Customers in the Global Search index, with their content as the framework writes it."""
	site.frappe.get_meta.return_value.has_field.return_value = True
	contents = {
		JANE: customer_content(
			JANE,
			"Mobile No : +1 512 555 0142",
			"Email Id : jane@example.com",
			"Phone Digits : 15125550142 5125550142",
		),
		"Jane Smith": customer_content("Jane Smith", "Email Id : js@example.org"),
		"Peak Fitness Gym": customer_content("Peak Fitness Gym", "Email Id : desk@peak.example"),
		"Austin Fitness": customer_content("Austin Fitness", "Mobile No : +1 512 555 0100"),
		"Austin Mobile Gym Service": customer_content("Austin Mobile Gym Service"),
		"Best Fitness Equipment": customer_content("Best Fitness Equipment"),
		"Bestway Fitness": customer_content("Bestway Fitness"),
		"Bestway Rowing": customer_content("Bestway Rowing"),
	}
	site.index += [
		{"doctype": "Customer", "name": name, "content": content} for name, content in contents.items()
	]
	hidden = set()
	site.lists["Customer"] = readable_customers({name: {} for name in contents}, hidden)
	site.lists["Customer names"] = lambda kwargs: [[name, name] for name in contents]
	site.hidden_customers = hidden
	return site


@pytest.mark.parametrize(
	("query", "customers"),
	[
		("jane", [JANE, "Jane Smith"]),
		("alv", [JANE]),
		("Peak gym", ["Peak Fitness Gym"]),
		("jane alvarez", [JANE]),
		("desk@peak.example", ["Peak Fitness Gym"]),
		("example", [JANE, "Jane Smith", "Peak Fitness Gym"]),
		("austin service", ["Austin Mobile Gym Service"]),
		# "best" is a MyISAM stopword, so the query asks only "+fitness*": every customer with a word that starts "fitness".
		("best fitness", ["Austin Fitness", "Best Fitness Equipment", "Bestway Fitness", "Peak Fitness Gym"]),
	],
)
def test_a_customer_is_found_by_the_words_of_its_name_and_its_email_in_the_index(
	named_customers, query, customers
):
	assert customers_found(query) == sorted(customers)


def test_the_middle_of_a_word_does_not_find_a_customer(named_customers):
	assert module.find("varez") == []


def test_a_customer_found_by_a_word_shows_the_value_that_matched(named_customers):
	[row] = module.find("desk@peak.example")
	assert (row["customer_name"], row["kind"], row["match"]) == (
		"Peak Fitness Gym",
		"Customer",
		"desk@peak.example",
	)


def test_a_caller_who_may_not_read_customers_finds_none_by_a_word(named_customers):
	named_customers.denied.add("Customer")
	assert module.find("jane") == []


def test_a_customer_the_caller_may_not_read_is_not_found_by_a_word(named_customers):
	named_customers.hidden_customers.add("Jane Smith")
	assert customers_found("jane") == [JANE]


def test_a_full_email_finds_its_customer_among_many_with_the_same_mail_domain(named_customers):
	named_customers.index[:0] = [
		{
			"doctype": "Customer",
			"name": f"Gmail {n}",
			"content": customer_content(f"Gmail {n}", f"Email Id : person{n}@gmail.com"),
		}
		for n in range(GMAIL_CUSTOMERS)
	]
	named_customers.index.append(
		{
			"doctype": "Customer",
			"name": "Jane Doe",
			"content": customer_content("Jane Doe", "Email Id : jane.doe@gmail.com"),
		}
	)
	named_customers.lists["Customer"] = readable_customers(
		{hit["name"]: {} for hit in named_customers.index}, set()
	)
	[row] = module.find("jane.doe@gmail.com")
	assert (row["customer"], row["match"]) == ("Jane Doe", "jane.doe@gmail.com")
