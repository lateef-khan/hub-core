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


def unit(serial_no):
	return {"serial_no": serial_no, "item_code": serial_no.split("-")[0]}


def issue(name, serial_no, open=True):
	return {"name": name, "serial_no": serial_no, "open": open, "status": "Open" if open else "Closed"}


def summary(**parts):
	return {
		"customer": {"name": "Jane Alvarez"},
		"units": [unit(F85), unit(E35)],
		"issues": [],
		"claims": [],
		"rmas": [],
		"visits": [],
		"hidden": [],
		**parts,
	}


def answer_for(lists, doctype, kwargs):
	"""What `frappe.get_list` answers: `lists[doctype]`. When that is a dict, the rows of the first key that the call
	filters on. A list of names and ids asked with `as_list` is `lists[doctype + " names"]`."""
	answer = lists.get(f"{doctype} names" if kwargs.get("as_list") else doctype, [])
	if isinstance(answer, dict):
		return next((rows for key, rows in answer.items() if key in kwargs.get("filters", {})), [])
	return answer


@pytest.fixture
def site():
	"""A site where the caller may do everything; a test names the DocTypes it may not read in `site.denied`, or create
	in `site.no_create`, and what each DocType lists in `site.lists`."""
	denied, no_create, lists = set(), set(), {}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "customer_summary") as customer_summary,
		mock.patch.object(module, "history") as history,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "shorten", side_effect=lambda text: text),
		mock.patch.object(module, "cstr", side_effect=lambda value: "" if value is None else str(value)),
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
		customer_summary.summary_of.return_value = summary()
		customer_summary.CUSTOMER = "Customer"
		customer_summary.SERIAL_NO = "Serial No"
		customer_summary.ISSUE = "Issue"
		customer_summary.WARRANTY_CLAIM = "Warranty Claim"
		customer_summary.RMA = "RMA"
		yield SimpleNamespace(
			frappe=frappe,
			customer_summary=customer_summary,
			history=history,
			denied=denied,
			no_create=no_create,
			lists=lists,
		)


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


def machine(machines, serial_no):
	return next(row for row in machines if row["serial_no"] == serial_no)


def test_a_unit_with_an_open_case_gets_make_claim_from_that_case_and_an_idle_one_start_rma(site):
	site.customer_summary.summary_of.return_value = summary(issues=[issue("ISS-1", F85)])
	machines = module.get("Jane Alvarez")["machines"]
	assert machine(machines, F85)["case"]["name"] == "ISS-1"
	assert machine(machines, F85)["next"] == {"action": "make_claim", "issue": "ISS-1"}
	assert machine(machines, E35)["next"] == {"action": "start_rma"}


def test_a_finished_case_does_not_count_as_open_work(site):
	site.customer_summary.summary_of.return_value = summary(issues=[issue("ISS-0", E35, open=False)])
	machines = module.get("Jane Alvarez")["machines"]
	assert machine(machines, E35)["case"] is None
	assert machine(machines, E35)["next"] == {"action": "start_rma"}


def test_a_unit_with_an_open_claim_has_it_and_no_step(site):
	site.customer_summary.summary_of.return_value = summary(
		issues=[issue("ISS-1", F85)], claims=[{"name": "WC-1", "serial_no": F85, "issue": "ISS-1"}]
	)
	row = machine(module.get("Jane Alvarez")["machines"], F85)
	assert (row["claim"]["name"], row["next"]) == ("WC-1", None)


def test_a_unit_on_the_line_of_an_open_return_has_it_and_no_step(site):
	site.customer_summary.summary_of.return_value = summary(
		rmas=[{"name": "RMA-1", "status": "Draft", "issue": None}]
	)
	site.frappe.get_all.return_value = [SimpleNamespace(parent="RMA-1", serial_no=E35)]
	row = machine(module.get("Jane Alvarez")["machines"], E35)
	assert (row["rma"]["name"], row["next"]) == ("RMA-1", None)
	assert machine(module.get("Jane Alvarez")["machines"], F85)["rma"] is None


def test_the_lines_of_the_returns_are_asked_once_and_not_at_all_when_there_are_none(site):
	module.get("Jane Alvarez")
	site.frappe.get_all.assert_not_called()
	site.customer_summary.summary_of.return_value = summary(
		rmas=[{"name": "RMA-1", "status": "Draft"}, {"name": "RMA-2", "status": "Authorized"}]
	)
	module.get("Jane Alvarez")
	site.frappe.get_all.assert_called_once()
	assert site.frappe.get_all.call_args.kwargs["filters"]["parent"] == ("in", ["RMA-1", "RMA-2"])


def test_a_unit_is_not_called_idle_when_the_caller_cannot_read_the_work_that_would_say_so(site):
	site.customer_summary.summary_of.return_value = summary(hidden=["Issue"])
	machines = module.get("Jane Alvarez")["machines"]
	assert [row["next"] for row in machines] == [None, None]


def test_no_step_is_offered_to_a_caller_who_may_not_create_what_it_opens(site):
	site.no_create.update({"Warranty Claim", "RMA"})
	site.customer_summary.summary_of.return_value = summary(issues=[issue("ISS-1", F85)])
	assert [row["next"] for row in module.get("Jane Alvarez")["machines"]] == [None, None]


# --- the rest of the page --------------------------------------------------------------------------------------------


def test_right_now_counts_the_open_cases_the_visits_the_draft_returns_and_the_open_orders(site):
	site.customer_summary.summary_of.return_value = summary(
		issues=[issue("ISS-1", F85), issue("ISS-2", None), issue("ISS-0", E35, open=False)],
		visits=[{"name": "TASK-1"}],
		rmas=[{"name": "RMA-1", "status": "Draft"}, {"name": "RMA-2", "status": "Authorized"}],
	)
	site.lists["Sales Order"] = [{"name": "SO-1"}, {"name": "SO-2"}]
	assert module.get("Jane Alvarez")["now"] == {"cases": 2, "visits": 1, "draft_rmas": 1, "orders": 2}


def test_orders_are_the_sales_orders_that_are_not_finished(site):
	module.get("Jane Alvarez")
	order_call = next(call for call in site.frappe.get_list.call_args_list if call.args[0] == "Sales Order")
	assert order_call.kwargs["filters"] == {
		"customer": "Jane Alvarez",
		"status": ("not in", ("Completed", "Cancelled", "Closed")),
	}


def test_orders_the_caller_may_not_read_are_empty_and_named_in_hidden(site):
	site.denied.add("Sales Order")
	result = module.get("Jane Alvarez")
	assert (result["orders"], result["now"]["orders"]) == ([], 0)
	assert "Sales Order" in result["hidden"]


def test_the_chat_is_the_conversation_of_the_latest_case_that_has_one(site):
	site.lists["Issue"] = {
		"conversation_url": [SimpleNamespace(conversation_url="https://chat.example.com/c/42")]
	}
	assert module.get("Jane Alvarez")["chat_url"] == "https://chat.example.com/c/42"


def test_there_is_no_chat_when_no_case_has_a_conversation_or_the_cases_are_unreadable(site):
	assert module.get("Jane Alvarez")["chat_url"] is None
	site.lists["Issue"] = {
		"conversation_url": [SimpleNamespace(conversation_url="https://chat.example.com/c/42")]
	}
	site.denied.add("Issue")
	assert module.get("Jane Alvarez")["chat_url"] is None


# --- the history -----------------------------------------------------------------------------------------------------


def event(when, kind, name=None):
	return HistoryEvent(when=when, kind=kind, doctype="Issue", name=name, status="Open", detail="text")


def test_the_history_merges_the_units_events_newest_first_and_tags_each_with_its_unit(site):
	by_unit = {
		F85: [event(date(2026, 10, 21), "Issue", "ISS-1"), event(date(2026, 7, 23), "Stock Out")],
		E35: [event(datetime(2026, 8, 1, 9, 30), "Installed")],
	}
	site.history.events_for.side_effect = lambda serial_no: by_unit[serial_no]
	rows = module.get("Jane Alvarez")["history"]
	assert [(row["kind"], row["serial_no"], row["when"]) for row in rows] == [
		("Issue", F85, "2026-10-21"),
		("Installed", E35, "2026-08-01T09:30:00"),
		("Stock Out", F85, "2026-07-23"),
	]


def test_the_history_has_the_cases_without_a_unit_and_the_returns_with_no_unit_tag(site):
	site.lists["Issue"] = {
		"serial_no": [
			SimpleNamespace(
				name="ISS-9", opening_date=date(2026, 9, 1), status="Open", subject="Call about noise"
			)
		]
	}
	site.lists["RMA"] = [SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Draft")]
	rows = module.get("Jane Alvarez")["history"]
	assert [(row["kind"], row["name"], row["serial_no"], row["detail"]) for row in rows] == [
		("RMA", "RMA-1", None, None),
		("Issue", "ISS-9", None, "Call about noise"),
	]


def test_the_history_leaves_out_a_return_that_the_history_of_a_shown_unit_has(site):
	site.customer_summary.summary_of.return_value = summary(units=[unit(E35)])
	site.lists["RMA"] = [
		SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Draft"),
		SimpleNamespace(name="RMA-2", posting_date=date(2026, 9, 1), status="Draft"),
	]
	site.frappe.get_all.return_value = [
		SimpleNamespace(parent="RMA-1", serial_no=E35, replacement_serial_no=None),
		SimpleNamespace(parent="RMA-2", serial_no="SN-SOLD-ON", replacement_serial_no=None),
	]
	rows = module.get("Jane Alvarez")["history"]
	assert [(row["name"], row["serial_no"]) for row in rows] == [("RMA-2", None)]


def test_the_history_leaves_out_a_return_whose_replacement_is_a_shown_unit(site):
	site.customer_summary.summary_of.return_value = summary(units=[unit(E35)])
	site.lists["RMA"] = [SimpleNamespace(name="RMA-1", posting_date=date(2026, 10, 1), status="Completed")]
	site.frappe.get_all.return_value = [
		SimpleNamespace(parent="RMA-1", serial_no="SN-OLD", replacement_serial_no=E35)
	]
	assert module.get("Jane Alvarez")["history"] == []


def test_the_history_is_cut_to_the_latest_events_and_to_the_first_units(site):
	units = [unit(f"U-{n}") for n in range(module.HISTORY_UNITS + 5)]
	site.customer_summary.summary_of.return_value = summary(units=units)
	site.history.events_for.side_effect = lambda serial_no: [
		event(date(2026, 1, 1 + int(serial_no[2:]) % 28), "Issue", f"ISS-{serial_no}") for _ in range(3)
	]
	rows = module.get("Jane Alvarez")["history"]
	assert len(rows) == module.HISTORY_LIMIT
	assert site.history.events_for.call_count == module.HISTORY_UNITS
	assert [row["when"] for row in rows] == sorted((row["when"] for row in rows), reverse=True)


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


def test_a_caller_may_ask_for_more_customers_than_the_picker_shows_but_never_more_than_the_ceiling(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	rows = [customer_row(f"Customer {n}") for n in range(module.FIND_MAX + 5)]
	site.lists["Customer"] = rows
	site.lists["Customer names"] = [[row.name, row.name] for row in rows]
	assert len(module.find("Customer", limit=25)) == 25
	assert len(module.find("Customer", limit=10**6)) == module.FIND_MAX
	assert len(module.find("Customer", limit=0)) == module.FIND_LIMIT
	assert len(module.find("Customer", limit="abc")) == module.FIND_LIMIT
