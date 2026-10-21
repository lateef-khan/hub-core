# License: MIT

from unittest import mock

import pytest

from hub_erp.shop import search as module


def rows(*codes):
	return [{"item_code": code} for code in codes]


def codes(items):
	return [item["item_code"] for item in items]


def test_the_part_with_the_typed_code_goes_first_and_the_others_keep_their_order():
	assert codes(module.put_exact_first(rows("A-1234", "B-12", "12", "C-312"), "12")) == [
		"12",
		"A-1234",
		"B-12",
		"C-312",
	]


def test_the_code_match_ignores_case_and_the_spaces_around_the_term():
	assert codes(module.put_exact_first(rows("x-1", "AB-7", "ab-7x"), "  ab-7 ")) == ["AB-7", "x-1", "ab-7x"]


@pytest.mark.parametrize("term", ["", "   ", None])
def test_an_empty_term_leaves_the_order_alone(term):
	assert codes(module.put_exact_first(rows("B", "A"), term)) == ["B", "A"]


@pytest.fixture
def listing():
	"""Webshop's listing call returns page one of a search for "5512": the exact part is not on it. The
	published part 5512 exists."""
	page = {"items": [{"item_code": "A-5512"}, {"item_code": "B-5512"}], "settings": {}, "items_count": 9}
	with (
		mock.patch.object(module, "webshop_get_product_filter_data", return_value=page),
		mock.patch.object(
			module, "_published_code", side_effect=lambda term: "5512" if term == "5512" else None
		),
		mock.patch.object(module, "_listing_row", return_value={"item_code": "5512"}),
	):
		yield page


def test_page_one_of_a_plain_search_gets_the_exact_part_in_front_and_keeps_every_hit(listing):
	result = module.get_product_filter_data({"search": "5512"})

	assert codes(result["items"]) == ["5512", "A-5512", "B-5512"]
	assert result["items_count"] == 9


def test_a_later_page_does_not_get_the_part_added(listing):
	result = module.get_product_filter_data({"search": "5512", "start": 6})

	assert codes(result["items"]) == ["A-5512", "B-5512"]


def test_a_later_page_of_a_plain_search_drops_the_part_page_one_shows(listing):
	listing["items"].insert(1, {"item_code": "5512"})

	result = module.get_product_filter_data({"search": "5512", "start": 6})

	assert codes(result["items"]) == ["A-5512", "B-5512"]


def test_a_later_page_of_a_filtered_search_keeps_the_part_in_front(listing):
	listing["items"].append({"item_code": "5512"})

	result = module.get_product_filter_data({"search": "5512", "start": 6, "item_group": "Rollers"})

	assert codes(result["items"]) == ["5512", "A-5512", "B-5512"]


def test_a_category_filter_does_not_get_the_part_added(listing):
	result = module.get_product_filter_data({"search": "5512", "item_group": "Rollers"})

	assert codes(result["items"]) == ["A-5512", "B-5512"]


def test_the_part_already_on_the_page_moves_to_the_front(listing):
	listing["items"].append({"item_code": "5512"})

	result = module.get_product_filter_data('{"search": "5512"}')

	assert codes(result["items"]) == ["5512", "A-5512", "B-5512"]


def test_a_failed_webshop_query_is_returned_as_it_is():
	with mock.patch.object(module, "webshop_get_product_filter_data", return_value={"exc": "Something"}):
		assert module.get_product_filter_data({"search": "5512"}) == {"exc": "Something"}
