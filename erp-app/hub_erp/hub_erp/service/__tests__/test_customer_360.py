# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import customer_360 as module
from hub_erp.service.types.history_event import HistoryEvent

F85 = "F85-JA-0001"
E35 = "E35-JA-0007"
TT8 = "TT8-JA-0003"
JANE = "Jane Alvarez"


def unit(serial_no):
	return {"serial_no": serial_no, "item_code": serial_no.split("-")[0]}


def issue(name, serial_no):
	return {"name": name, "serial_no": serial_no, "status": "Open"}


def answer_for(lists, doctype, kwargs):
	"""What `frappe.get_list` answers: `lists[doctype]`. When that is a function, what it answers for the call's keyword
	arguments. A list of names and ids asked with `as_list` is `lists[doctype + " names"]`."""
	answer = lists.get(f"{doctype} names" if kwargs.get("as_list") else doctype, [])
	return answer(kwargs) if callable(answer) else answer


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
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "customer_summary") as customer_summary,
		mock.patch.object(module, "history") as history,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "shorten", side_effect=lambda text: text),
		mock.patch.object(module, "cstr", side_effect=lambda value: "" if value is None else str(value)),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value)),
		mock.patch.object(
			module, "getdate", side_effect=lambda when: when.date() if isinstance(when, datetime) else when
		),
	):
		frappe.has_permission.side_effect = lambda doctype, ptype="read", doc=None: (
			doctype not in (no_create if ptype == "create" else denied)
		)
		frappe.get_list.side_effect = lambda doctype, **kwargs: answer_for(lists, doctype, kwargs)
		frappe.get_all.return_value = []
		history.events_for.return_value = []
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
			history=history,
			denied=denied,
			no_create=no_create,
			lists=lists,
			counts=counts,
			units=units,
		)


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


# --- the history -----------------------------------------------------------------------------------------------------


def event(when, kind, name=None):
	return HistoryEvent(when=when, kind=kind, doctype="Issue", name=name, status="Open", detail="text")


def names_of_units(site, *serial_nos):
	"""The units whose history is read: `Serial No` listed with `pluck`, as many as asked for."""
	site.lists["Serial No"] = lambda kwargs: list(serial_nos)[: kwargs["page_length"]]


def test_the_history_merges_the_units_events_newest_first_and_tags_each_with_its_unit(site):
	names_of_units(site, F85, E35)
	by_unit = {
		F85: [event(date(2026, 10, 21), "Issue", "ISS-1"), event(date(2026, 7, 23), "Stock Out")],
		E35: [event(datetime(2026, 8, 1, 9, 30), "Installed")],
	}
	site.history.events_for.side_effect = lambda serial_no: by_unit[serial_no]
	rows = module.history_page(JANE)["rows"]
	assert [(row["kind"], row["serial_no"], row["when"]) for row in rows] == [
		("Issue", F85, "2026-10-21"),
		("Installed", E35, "2026-08-01T09:30:00"),
		("Stock Out", F85, "2026-07-23"),
	]


def test_the_history_comes_a_page_at_a_time_newest_first_and_each_page_names_where_the_next_starts(site):
	names_of_units(site, F85)
	site.history.events_for.return_value = [
		event(date(2026, 1, day), "Issue", f"ISS-{day}") for day in range(1, 8)
	]
	first = module.history_page(JANE, 0, 3)
	second = module.history_page(JANE, first["next_start"], 3)
	last = module.history_page(JANE, second["next_start"], 3)
	assert [[row["name"] for row in page["rows"]] for page in (first, second, last)] == [
		["ISS-7", "ISS-6", "ISS-5"],
		["ISS-4", "ISS-3", "ISS-2"],
		["ISS-1"],
	]
	assert [page["next_start"] for page in (first, second, last)] == [3, 6, None]
	assert {page["total"] for page in (first, second, last)} == {7}


def test_the_history_has_the_cases_without_a_unit_and_the_returns_with_no_unit_tag(site):
	site.lists["Issue"] = [
		SimpleNamespace(
			name="ISS-9", opening_date=date(2026, 9, 1), status="Open", subject="Call about noise"
		)
	]
	site.lists["RMA"] = [SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Draft")]
	rows = module.history_page(JANE)["rows"]
	assert [(row["kind"], row["name"], row["serial_no"], row["detail"]) for row in rows] == [
		("RMA", "RMA-1", None, None),
		("Issue", "ISS-9", None, "Call about noise"),
	]


def test_the_history_leaves_out_a_return_that_the_history_of_a_shown_unit_has(site):
	names_of_units(site, E35)
	site.lists["RMA"] = [
		SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Draft"),
		SimpleNamespace(name="RMA-2", posting_date=date(2026, 9, 1), status="Draft"),
	]
	site.frappe.get_all.return_value = [
		SimpleNamespace(parent="RMA-1", serial_no=E35, replacement_serial_no=None),
		SimpleNamespace(parent="RMA-2", serial_no="SN-SOLD-ON", replacement_serial_no=None),
	]
	rows = module.history_page(JANE)["rows"]
	assert [(row["name"], row["serial_no"]) for row in rows] == [("RMA-2", None)]


def test_the_history_leaves_out_a_return_whose_replacement_is_a_shown_unit(site):
	names_of_units(site, E35)
	site.lists["RMA"] = [SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Completed")]
	site.frappe.get_all.return_value = [
		SimpleNamespace(parent="RMA-1", serial_no="SN-OLD", replacement_serial_no=E35)
	]
	assert module.history_page(JANE)["rows"] == []


def test_the_history_reads_the_first_units_only_and_all_of_their_events(site):
	serial_nos = [f"U-{n}" for n in range(module.HISTORY_UNITS + 5)]
	names_of_units(site, *serial_nos)
	site.history.events_for.side_effect = lambda serial_no: [
		event(date(2026, 1, 1 + int(serial_no[2:]) % 28), "Issue", f"ISS-{serial_no}") for _ in range(3)
	]
	page = module.history_page(JANE, 0, module.PAGE_MAX)
	assert [call.args[0] for call in site.history.events_for.call_args_list] == serial_nos[
		: module.HISTORY_UNITS
	]
	assert page["total"] == 3 * module.HISTORY_UNITS
	assert [row["when"] for row in page["rows"]] == sorted(
		(row["when"] for row in page["rows"]), reverse=True
	)


def test_the_history_of_a_caller_who_may_not_read_serial_nos_has_no_unit_events(site):
	site.denied.add("Serial No")
	assert module.history_page(JANE) == {"rows": [], "total": 0, "next_start": None}
	site.history.events_for.assert_not_called()


# --- the search ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("query", ["", " ", "J", None])
def test_a_search_too_short_finds_nothing_and_asks_nothing(site, query):
	assert module.find(query) == []
	site.frappe.get_list.assert_not_called()


def customer_row(name="Jane Alvarez", mobile="+1 512 555 0142", email="jane@example.com"):
	return SimpleNamespace(name=name, customer_name=name, mobile_no=mobile, email_id=email)


def or_filters_of(site):
	"""The fieldnames of the Customer search, as the first call to `get_list` made it."""
	return site.frappe.get_list.call_args_list[0].kwargs["or_filters"]


def test_a_customer_is_found_by_name_phone_or_email_and_shows_its_phone_and_email(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Customer"] = [customer_row()]
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"]]
	[found] = module.find("jane")
	assert found == {
		"customer": "Jane Alvarez",
		"customer_name": "Jane Alvarez",
		"kind": "Customer",
		"match": "+1 512 555 0142 · jane@example.com",
	}
	assert [fieldname for fieldname, *_rest in or_filters_of(site)] == [
		"customer_name",
		"name",
		"email_id",
		"mobile_no",
	]


def test_a_phone_typed_without_spaces_is_also_searched_by_its_digits_when_the_field_is_there(site):
	site.frappe.get_meta.return_value.has_field.return_value = True
	module.find("(512) 555-0142")
	assert ["phone_digits", "like", "%5125550142%"] in or_filters_of(site)


def test_a_few_digits_are_not_searched_as_a_phone(site):
	site.frappe.get_meta.return_value.has_field.return_value = True
	module.find("F85")
	assert "phone_digits" not in [fieldname for fieldname, *_rest in or_filters_of(site)]


def test_a_serial_no_or_an_order_number_finds_the_owner(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Serial No"] = [SimpleNamespace(name=F85, customer="Jane Alvarez")]
	site.lists["Sales Order"] = [SimpleNamespace(name="SAL-ORD-2026-00007", customer="Peak Fitness Gym")]
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"], ["Peak Fitness Gym", "Peak"]]
	assert [(row["customer_name"], row["kind"], row["match"]) for row in module.find("2026")] == [
		("Jane Alvarez", "Serial No", F85),
		("Peak", "Sales Order", "SAL-ORD-2026-00007"),
	]


def test_the_same_customer_is_listed_once_for_each_thing_that_points_at_it(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.lists["Serial No"] = [SimpleNamespace(name=F85, customer="Jane Alvarez")] * 2
	site.lists["Customer names"] = [["Jane Alvarez", "Jane Alvarez"]]
	assert [row["match"] for row in module.find("F85")] == [F85]


def test_a_doctype_the_caller_may_not_read_is_skipped_and_the_customers_name_falls_back_to_its_id(site):
	site.denied.update({"Customer", "Sales Order"})
	site.lists["Serial No"] = [SimpleNamespace(name=F85, customer="CUST-0001")]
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
