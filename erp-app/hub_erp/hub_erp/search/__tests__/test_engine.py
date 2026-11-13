# License: MIT

import pytest

from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite
from hub_erp.search.rule import SearchRule

SERIAL = SearchRule("Serial No")
CUSTOMER = SearchRule("Customer", fields_prefix=("customer_name",), words=True)


@pytest.fixture
def site():
	site = FakeSite()
	with site.serving(engine):
		yield site


def names(rows):
	return [row["name"] for row in rows]


def serials(site, *numbers):
	for number in numbers:
		site.add("Serial No", number, customer="Jane Alvarez")


def test_the_number_typed_exactly_comes_first_then_the_numbers_that_start_with_it(site):
	serials(site, "T850", "T85-1", "E35-1", "T85")

	assert names(engine.find("Serial No", "T85", rule=SERIAL)) == ["T85", "T85-1", "T850"]


def test_the_middle_of_a_number_finds_nothing(site):
	serials(site, "F85-JA-0001")

	assert engine.find("Serial No", "85-JA", rule=SERIAL) == []


def test_spaces_around_the_text_do_not_count(site):
	serials(site, "T85-1")

	assert names(engine.find("Serial No", "  T85 ", rule=SERIAL)) == ["T85-1"]


@pytest.mark.parametrize(
	("typed", "found"),
	[("50%", ["50%-A"]), ("A_1", ["A_1"]), ("C\\1", ["C\\1"])],
)
def test_a_percent_sign_an_underscore_or_a_backslash_typed_is_matched_as_typed(site, typed, found):
	serials(site, "50%-A", "500-B", "A_1", "AB1", "C\\1", "C11")

	assert names(engine.find("Serial No", typed, rule=SERIAL)) == found


def test_the_filters_of_the_caller_stay_with_the_text(site):
	site.add("Serial No", "T85-1", customer="Jane Alvarez")
	site.add("Serial No", "T85-2", customer="Peak Fitness Gym")

	assert names(engine.find("Serial No", "T85", {"customer": "Jane Alvarez"}, rule=SERIAL)) == ["T85-1"]
	assert names(
		engine.find("Serial No", "T85", [["Serial No", "customer", "=", "Peak Fitness Gym"]], rule=SERIAL)
	) == ["T85-2"]


def test_a_document_the_caller_may_not_read_is_not_found(site):
	serials(site, "T85-1", "T85-2")
	site.hidden.add(("Serial No", "T85-1"))

	assert names(engine.find("Serial No", "T85", rule=SERIAL)) == ["T85-2"]


def test_a_caller_who_may_not_search_the_doctype_finds_nothing(site):
	serials(site, "T85-1")
	site.denied.add("Serial No")

	assert engine.find("Serial No", "T85", rule=SERIAL) == []


def test_a_server_caller_that_scoped_the_read_itself_reads_past_the_callers_rights(site):
	serials(site, "T85-1")
	site.hidden.add(("Serial No", "T85-1"))

	assert names(engine.find("Serial No", "T85", rule=SERIAL, ignore_permissions=True)) == ["T85-1"]


def test_the_page_asked_for_is_cut_from_the_numbers_in_order(site):
	serials(site, *(f"T85-{n}" for n in range(1, 8)))

	assert names(engine.find("Serial No", "T85", start=2, page_len=3, rule=SERIAL)) == [
		"T85-3",
		"T85-4",
		"T85-5",
	]


def test_the_rows_hold_the_fields_asked_for(site):
	site.add("Serial No", "T85-1", customer="Jane Alvarez", item_code="T85")

	assert engine.find("Serial No", "T85", fields=["name", "item_code"], rule=SERIAL) == [
		{"name": "T85-1", "item_code": "T85"}
	]


def test_a_doctype_with_no_rule_is_refused(site):
	with pytest.raises(Exception, match="Bike has no search rule"):
		engine.find("Bike", "T85")


# --- an indexed field from its start, and the words through Global Search -----------------------------------------------


def customers(site):
	"""Three customers. Global Search holds the first two; the third was saved since its last sync."""
	site.add("Customer", "CUST-0001", customer_name="Jane Alvarez")
	site.add("Customer", "CUST-0002", customer_name="Peak Fitness Gym")
	site.add("Customer", "CUST-0003", customer_name="Janet Lee")
	site.indexed(
		"Customer",
		"CUST-0001",
		"Customer Name : Jane Alvarez",
		"Email Id : jane@example.com",
		"ID : CUST-0001",
	)
	site.indexed("Customer", "CUST-0002", "Customer Name : Peak Fitness Gym", "ID : CUST-0002")


def test_an_indexed_field_is_matched_from_its_start(site):
	customers(site)

	assert names(
		engine.find("Customer", "jane", rule=SearchRule("Customer", fields_prefix=("customer_name",)))
	) == [
		"CUST-0001",
		"CUST-0003",
	]


def test_the_middle_of_an_indexed_field_finds_nothing(site):
	customers(site)

	assert (
		engine.find("Customer", "varez", rule=SearchRule("Customer", fields_prefix=("customer_name",))) == []
	)


@pytest.mark.parametrize(
	("typed", "found"),
	[("alv", ["CUST-0001"]), ("fitness gym", ["CUST-0002"]), ("jane@example.com", ["CUST-0001"])],
)
def test_a_document_is_found_by_the_start_of_the_words_it_holds_in_global_search(site, typed, found):
	customers(site)

	assert (
		names(engine.find("Customer", typed, rule=SearchRule("Customer", number=False, words=True))) == found
	)


def test_a_stopword_in_the_text_is_left_out_and_the_other_words_find_the_document(site):
	site.add("Customer", "CUST-0004", customer_name="Best Electronics")
	site.indexed("Customer", "CUST-0004", "Customer Name : Best Electronics", "ID : CUST-0004")

	assert names(
		engine.find("Customer", "best electronics", rule=SearchRule("Customer", number=False, words=True))
	) == ["CUST-0004"]


def test_the_middle_of_a_word_finds_nothing(site):
	customers(site)

	assert engine.find("Customer", "varez", rule=SearchRule("Customer", number=False, words=True)) == []


def test_a_word_hit_the_caller_may_not_read_or_outside_the_filters_is_left_out(site):
	customers(site)
	site.hidden.add(("Customer", "CUST-0001"))

	assert engine.find("Customer", "alvarez", rule=CUSTOMER) == []
	assert engine.find("Customer", "peak", {"customer_name": "Someone Else"}, rule=CUSTOMER) == []


def test_the_number_then_the_fields_then_the_words_each_document_once(site):
	customers(site)
	site.add("Customer", "JANE-01", customer_name="Jane Doe")
	site.indexed("Customer", "JANE-01", "Customer Name : Jane Doe")

	assert names(engine.find("Customer", "jane", rule=CUSTOMER)) == [
		"JANE-01",
		"CUST-0001",
		"CUST-0003",
	]


def test_a_part_is_not_asked_once_the_page_is_full(site):
	customers(site)

	engine.find("Customer", "jane", page_len=2, rule=CUSTOMER)

	assert not [
		read for read in site.reads if ["Customer", "name", "in", ["CUST-0001"]] in read[2]["filters"]
	]
	assert len(site.reads) == 2


def test_the_value_a_word_matched_comes_with_its_document(site):
	customers(site)

	[(row, value)] = engine.words_matching("Customer", "jane@example.com", limit=10)

	assert (row["name"], value) == ("CUST-0001", "jane@example.com")


def test_a_filtered_search_finds_its_document_past_the_first_global_search_rows(site):
	for number in range(1, 8):
		name = f"TASK-{number}"
		site.add("Task", name, subject="Treadmill belt")
		site.indexed("Task", name, "Subject : Treadmill belt")
	rule = SearchRule("Task", number=False, words=True)

	found = engine.find("Task", "belt", [["Task", "name", "in", ["TASK-7"]]], page_len=1, rule=rule)

	assert names(found) == ["TASK-7"]


def test_a_search_finds_the_one_document_the_user_may_read_past_the_first_global_search_rows(site):
	for number in range(1, 8):
		name = f"TASK-{number}"
		site.add("Task", name, subject="Treadmill belt")
		site.indexed("Task", name, "Subject : Treadmill belt")
		if number != 7:
			site.hidden.add(("Task", name))
	rule = SearchRule("Task", number=False, words=True)

	assert names(engine.find("Task", "belt", page_len=1, rule=rule)) == ["TASK-7"]


def test_a_document_is_found_by_a_link_to_a_document_the_linked_rule_finds(site):
	customers(site)
	site.add("Task", "TASK-1", customer="CUST-0001")
	site.add("Task", "TASK-2", customer="CUST-0002")
	rule = SearchRule("Task", number=False, linked=(("customer", "Customer"),))

	assert names(engine.find("Task", "alvarez", rule=rule)) == ["TASK-1"]
	assert engine.find("Task", "varez", rule=rule) == []


# --- an outside index: ERPNext's Item Search Index ----------------------------------------------------------------------

ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


def items(site, *, built=True):
	site.add("Item", "BELT-T85", item_name="Drive belt for the T85")
	site.add("Item", "T85", item_name="T85 Treadmill")
	site.add("Item", "T85-DECK", item_name="Deck board")
	site.add("Item", "E35", item_name="E35 Elliptical")
	site.item_search_index(ITEM_INDEX, built=built)


def test_an_item_is_found_by_its_code_exactly_then_from_its_start_then_by_the_text_anywhere(site):
	items(site)

	assert names(engine.find("Item", "t85")) == ["T85", "T85-DECK", "BELT-T85"]


def test_an_item_is_found_by_the_middle_of_a_word_of_its_name(site):
	items(site)

	assert names(engine.find("Item", "llipt")) == ["E35"]


def test_an_item_search_shorter_than_three_characters_finds_nothing(site):
	items(site)

	assert engine.find("Item", "T8") == []


def test_an_item_search_where_the_index_cannot_answer_reads_the_item_table_for_the_page(site):
	items(site, built=False)

	assert names(engine.find("Item", "t85")) == ["T85", "T85-DECK", "BELT-T85"]
	assert names(engine.find("Item", "llipt")) == ["E35"]
	assert engine.find("Item", "T8") == []


@pytest.mark.parametrize(("typed", "found"), [("BELT-50%", ["BELT-50%"]), ("PART-A_1", ["PART-A_1"])])
def test_a_percent_sign_or_an_underscore_in_an_item_search_is_matched_as_typed(site, typed, found):
	site.add("Item", "BELT-50%", item_name="Belt, 50% off")
	site.add("Item", "BELT-500", item_name="Belt 500")
	site.add("Item", "PART-A_1", item_name="Part")
	site.add("Item", "PART-AB1", item_name="Part")
	site.item_search_index(ITEM_INDEX)

	assert names(engine.find("Item", typed)) == found


def test_an_item_search_keeps_the_callers_filters_and_rights(site):
	items(site)
	site.hidden.add(("Item", "T85"))

	assert names(engine.find("Item", "t85", [["Item", "item_name", "like", "%board%"]])) == ["T85-DECK"]
	assert names(engine.find("Item", "t85")) == ["T85-DECK", "BELT-T85"]


def test_a_template_or_a_disabled_item_is_found_by_the_start_of_its_code_only(site):
	items(site)
	site.add("Item", "T85-FRAME", item_name="T85 frame", has_variants=1)
	site.add("Item", "T85-OLD", item_name="Old T85", disabled=1)
	site.add("Item", "TREAD-T85", item_name="Tread for the T85", has_variants=1)

	assert names(engine.find("Item", "t85")) == ["T85", "T85-DECK", "T85-FRAME", "T85-OLD", "BELT-T85"]
	assert names(engine.find("Item", "frame")) == []


def found(query):
	"""The names a sub-query holds (`index_names_query`), read as the database reads them."""
	return query.names()


@pytest.mark.parametrize("built", [True, False])
def test_the_items_the_index_finds_are_a_query_another_query_holds_with_or_without_an_answer_from_the_index(
	site, built
):
	items(site, built=built)

	assert found(engine.index_names_query("Item", "t85")) == ["BELT-T85", "T85", "T85-DECK"]
	assert found(engine.index_names_query("Item", "llipt")) == ["E35"]


@pytest.mark.parametrize("built", [True, False])
def test_the_items_of_a_query_are_those_with_the_text_in_the_fields_asked(site, built):
	items(site, built=built)

	assert found(engine.index_names_query("Item", "85-d")) == ["T85-DECK"]
	assert found(engine.index_names_query("Item", "85-d", ["item_name"])) == []
	assert found(engine.index_names_query("Item", "deck", ["item_name"])) == ["T85-DECK"]


@pytest.mark.parametrize("built", [True, False])
def test_a_text_shorter_than_the_rules_fewest_characters_finds_no_item_in_a_query(site, built):
	items(site, built=built)

	assert found(engine.index_names_query("Item", "T8")) == []
	assert found(engine.index_names_query("Item", "  ")) == []


def test_a_template_or_a_disabled_item_is_in_a_query_by_the_start_of_its_code_only(site):
	items(site)
	site.add("Item", "T85-FRAME", item_name="T85 frame", has_variants=1)
	site.add("Item", "TREAD-T85", item_name="Tread for the T85", has_variants=1)

	assert found(engine.index_names_query("Item", "t85")) == ["BELT-T85", "T85", "T85-DECK", "T85-FRAME"]
	assert found(engine.index_names_query("Item", "frame")) == []


def test_a_template_is_in_a_query_as_any_other_item_when_the_index_cannot_answer(site):
	items(site, built=False)
	site.add("Item", "TREAD-T85", item_name="Tread for the T85", has_variants=1)

	assert "TREAD-T85" in found(engine.index_names_query("Item", "t85"))


# --- no fixed list cuts a search short ----------------------------------------------------------------------------------


def test_a_task_is_found_through_any_of_the_customers_its_text_finds_however_many(site):
	for number in range(1, 61):
		site.add("Customer", f"CUST-{number}", customer_name=f"Alvarez {number}")
		site.add("Task", f"TASK-{number}", customer=f"CUST-{number}")
	rule = SearchRule("Task", number=False, linked=(("customer", "Customer"),))

	assert len(engine.find("Task", "alvarez", page_len=100, rule=rule)) == 60


def test_an_item_template_or_disabled_item_is_found_by_the_start_of_its_code_however_many_share_it(site):
	items(site)
	for number in range(1, 1002):
		site.add("Item", f"T85-OLD-{number:04}", item_name="Old", disabled=1)

	assert len(engine.find("Item", "t85-old", page_len=2000)) == 1001


def test_a_word_hit_past_the_first_thousand_global_search_rows_is_found_by_a_filtered_search(site):
	for number in range(1, 1501):
		name = f"TASK-{number}"
		site.add("Task", name, subject="Treadmill belt")
		site.indexed("Task", name, "Subject : Treadmill belt")
	rule = SearchRule("Task", number=False, words=True)

	found = engine.find("Task", "belt", [["Task", "name", "in", ["TASK-1500"]]], page_len=1, rule=rule)

	assert names(found) == ["TASK-1500"]
