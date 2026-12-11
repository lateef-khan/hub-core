# License: MIT
"""The one search box of a list (docs/erp-app/search/list-search.md), on a small site: a Customer list, Sales Orders that point
at a customer through a Link field, Contacts that point at one through their `links` table of Dynamic Links (the framework's
own shape), and Issues, which Global Search Settings do not turn on."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.search import engine, list_search
from hub_erp.search.__tests__.fake_site import FakeSite, Field, full_text_match

# The DocTypes Global Search Settings turn on, in their order.
TURNED_ON = ["Customer", "Sales Order", "Contact", "Item"]


def field(fieldname, fieldtype, options=None):
	return SimpleNamespace(fieldname=fieldname, fieldtype=fieldtype, options=options, is_virtual=0)


def meta(*fields):
	return SimpleNamespace(
		fields=list(fields), get_table_fields=lambda: [df for df in fields if df.fieldtype == "Table"]
	)


class StatementTimeout(Exception):
	"""MariaDB's error 1969, past `max_statement_time`, as the database driver raises it (`args[0]` is the code)."""


def global_search_read(site, timed_out):
	"""What MariaDB answers to the one read of Global Search: the rows of the DocTypes asked for whose content has a word
	that starts with each `+word*`, at most the limit, in the table's order. Past the time cap it raises error 1969."""

	def read(query, values, as_dict=False):
		if timed_out:
			raise StatementTimeout(1969, "Query execution was interrupted (max_statement_time exceeded)")
		against, doctypes, limit = values
		match = full_text_match(Field("content")).Against(against.strip("+*"))
		return [hit for hit in site.index if hit["doctype"] in doctypes and match.holds(hit)][:limit]

	return read


@pytest.fixture
def site():
	site = FakeSite()
	site.metas["Customer"] = meta(field("customer_name", "Data"))
	site.metas["Sales Order"] = meta(
		field("customer", "Link", "Customer"), field("contact_person", "Link", "Contact")
	)
	site.metas["Contact"] = meta(field("first_name", "Data"), field("links", "Table", "Dynamic Link"))
	site.metas["Dynamic Link"] = meta(
		field("link_doctype", "Link", "DocType"), field("link_name", "Dynamic Link", "link_doctype")
	)
	site.metas["Item"] = meta(field("item_name", "Data"))
	site.metas["Issue"] = meta(field("customer", "Link", "Customer"))
	site.hooks = {list_search.SEARCH_BOX_HOOK: ["Customer", "Contact"]}
	site.can_read = set(TURNED_ON) | {"Issue"}
	site.timed_out = False
	with (
		site.serving(engine, list_search) as frappe,
		mock.patch.object(list_search, "get_doctypes_for_global_search", side_effect=lambda: list(TURNED_ON)),
		mock.patch.object(list_search, "cstr", side_effect=lambda value: "" if value is None else str(value)),
		mock.patch.object(list_search, "home_region", return_value="US"),
	):
		frappe.get_hooks.side_effect = lambda key: site.hooks.get(key, [])
		frappe.get_user.return_value.get_can_read.side_effect = lambda: list(site.can_read)
		frappe.db.sql.side_effect = lambda *args, **kwargs: global_search_read(site, site.timed_out)(
			*args, **kwargs
		)
		frappe.db.is_statement_timeout.side_effect = lambda error: error.args[0] == 1969
		yield site


def customer(site, name, customer_name):
	site.add("Customer", name, customer_name=customer_name)
	site.indexed("Customer", name, f"Customer Name : {customer_name}")


def sales_order(site, name, customer, *words):
	site.add("Sales Order", name, customer=customer)
	site.indexed("Sales Order", name, f"Customer : {customer}", *words)


def contact(site, name, *links, numbers=()):
	site.add("Contact", name, first_name=name)
	site.indexed("Contact", name, f"First Name : {name}", *(f"Number : {number}" for number in numbers))
	for link_doctype, link_name in links:
		site.add(
			"Dynamic Link",
			f"{name}-{link_name}",
			parenttype="Contact",
			parent=name,
			link_doctype=link_doctype,
			link_name=link_name,
		)


def test_a_customer_is_found_by_its_own_words_and_says_which_value_matched(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Pat Kim")

	assert list_search.find("Customer", "dana whit") == {
		"names": ["CUST-0001"],
		"why": {"CUST-0001": [{"value": "Dana Whitfield"}]},
		"too_many": False,
	}


def test_a_customer_is_found_by_the_start_of_its_id(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Pat Kim")

	assert list_search.find("Customer", "CUST-0002")["names"] == ["CUST-0002"]


def test_a_customer_is_found_through_a_sales_order_that_links_to_it_and_says_which_one(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Pat Kim")
	sales_order(site, "SO-0007", "CUST-0002", "PO No : 4471-RUSH")

	assert list_search.find("Customer", "4471") == {
		"names": ["CUST-0002"],
		"why": {"CUST-0002": [{"doctype": "Sales Order", "name": "SO-0007"}]},
		"too_many": False,
	}


def test_a_customer_is_found_through_the_links_table_of_a_contact_but_not_the_supplier_the_contact_also_links_to(
	site,
):
	customer(site, "CUST-0001", "Dana Whitfield")
	contact(site, "Morgan Reyes", ("Customer", "CUST-0001"), ("Supplier", "CUST-0009"))
	site.add("Customer", "CUST-0009", customer_name="Same id as the supplier")

	assert list_search.find("Customer", "morgan") == {
		"names": ["CUST-0001"],
		"why": {"CUST-0001": [{"doctype": "Contact", "name": "Morgan Reyes"}]},
		"too_many": False,
	}


def test_a_customer_found_two_ways_is_listed_once_with_both_reasons(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	sales_order(site, "SO-0001", "CUST-0001", "Notes : for Dana")
	sales_order(site, "SO-0002", "CUST-0001", "Notes : Dana again")

	assert list_search.find("Customer", "dana") == {
		"names": ["CUST-0001"],
		"why": {
			"CUST-0001": [
				{"value": "Dana Whitfield"},
				{"doctype": "Sales Order", "name": "SO-0001"},
				{"doctype": "Sales Order", "name": "SO-0002"},
			]
		},
		"too_many": False,
	}


def test_a_doctype_that_global_search_settings_do_not_turn_on_is_not_followed(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	site.add("Issue", "ISS-0001", customer="CUST-0001")
	site.indexed("Issue", "ISS-0001", "Subject : treadmill noise")

	assert list_search.find("Customer", "treadmill")["names"] == []


def test_a_doctype_the_caller_may_not_read_is_not_followed(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	sales_order(site, "SO-0007", "CUST-0001", "PO No : 4471-RUSH")
	site.can_read.discard("Sales Order")

	assert list_search.find("Customer", "4471")["names"] == []


def test_a_customer_the_caller_may_not_read_is_left_out(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Dana Ortiz")
	site.hidden.add(("Customer", "CUST-0002"))

	assert list_search.find("Customer", "dana")["names"] == ["CUST-0001"]


def test_text_of_fewer_than_three_characters_finds_nothing_and_reads_nothing(site):
	customer(site, "CUST-0001", "Dana Whitfield")

	assert list_search.find("Customer", " da ") == {"names": [], "why": {}, "too_many": False}
	assert site.reads == []


def test_a_search_that_reads_500_global_search_rows_says_there_are_too_many(site):
	for n in range(list_search.MOST_FOUND):
		customer(site, f"CUST-{n:04}", f"Dana {n}")

	answer = list_search.find("Customer", "dana")

	assert answer["too_many"] is True
	assert len(answer["names"]) == list_search.MOST_FOUND


def test_a_search_that_finds_more_than_500_documents_stops_at_500_and_says_there_are_too_many(site):
	for n in range(600):
		site.add("Customer", f"CUST-{n:04}", customer_name=f"Customer {n}")
	contact(site, "Front Desk", *(("Customer", f"CUST-{n:04}") for n in range(600)))

	answer = list_search.find("Customer", "front desk")

	assert answer["too_many"] is True
	assert len(answer["names"]) == list_search.MOST_FOUND


def test_a_search_past_the_time_cap_shows_no_rows_from_words_and_says_there_are_too_many(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	site.timed_out = True

	assert list_search.find("Customer", "dana") == {"names": [], "why": {}, "too_many": True}


@pytest.mark.parametrize("typed", ["(512) 555-0142", "5125550142", "+15125550142", "+1 512 555 0142"])
def test_a_phone_number_typed_any_way_finds_the_customer_of_the_contact_that_holds_it(site, typed):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Pat Kim")
	contact(site, "Morgan Reyes", ("Customer", "CUST-0001"), numbers=["+1-5125550142"])
	contact(site, "Sam Lee", ("Customer", "CUST-0002"), numbers=["+1-5125550199"])

	assert list_search.find("Customer", typed) == {
		"names": ["CUST-0001"],
		"why": {"CUST-0001": [{"doctype": "Contact", "name": "Morgan Reyes"}]},
		"too_many": False,
	}


def test_a_phone_number_finds_the_contact_on_the_contact_list_and_says_which_number_matched(site):
	contact(site, "Morgan Reyes", numbers=["+1-5125550142"])

	assert list_search.find("Contact", "(512) 555-0142")["why"] == {
		"Morgan Reyes": [{"value": "+1-5125550142"}]
	}


def test_the_start_of_a_number_finds_every_contact_whose_number_starts_with_it(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	customer(site, "CUST-0002", "Pat Kim")
	customer(site, "CUST-0003", "Northside Dealer")
	contact(site, "Morgan Reyes", ("Customer", "CUST-0001"), numbers=["+1-5125550142"])
	contact(site, "Sam Lee", ("Customer", "CUST-0002"), numbers=["+1-5125550199"])
	contact(site, "Jo Park", ("Customer", "CUST-0003"), numbers=["+1-3035550100"])

	assert list_search.find("Customer", "512555")["names"] == ["CUST-0001", "CUST-0002"]


def test_the_end_of_a_number_finds_nothing(site):
	customer(site, "CUST-0001", "Dana Whitfield")
	contact(site, "Morgan Reyes", ("Customer", "CUST-0001"), numbers=["+1-5125550142"])

	assert list_search.find("Customer", "0142")["names"] == []


def test_with_no_app_naming_a_list_no_list_has_the_box(site):
	site.hooks = {}

	assert list_search.lists_with_box() == []


def test_a_list_has_the_box_when_an_app_names_it_and_global_search_settings_turn_it_on(site):
	site.hooks[list_search.SEARCH_BOX_HOOK] = ["Customer", "Sales Order", "Issue"]

	assert list_search.lists_with_box() == ["Customer", "Sales Order"]


@pytest.mark.parametrize("doctype", ["Issue", "Sales Order"])
def test_a_list_with_no_search_box_is_refused(site, doctype):
	with pytest.raises(PermissionError):
		list_search.find(doctype, "dana")


def test_a_list_the_caller_may_not_read_is_refused(site):
	site.denied.add("Customer")

	with pytest.raises(PermissionError):
		list_search.find("Customer", "dana")
