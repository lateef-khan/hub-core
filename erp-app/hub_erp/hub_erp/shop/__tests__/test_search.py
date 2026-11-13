# License: MIT

from unittest import mock

import pytest

from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite
from hub_erp.shop import search as module

ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


def parts_site(*, built=True):
	"""A site whose Item Search Index holds the parts 5512, A-5512, B-5512 and a roller."""
	site = FakeSite()
	for code, name in {"5512": "Belt", "A-5512": "Belt kit", "B-5512": "Belt guard", "R-1": "Roller"}.items():
		site.add("Item", code, item_name=name)
	site.item_search_index(ITEM_INDEX, built=built)
	return site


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
		parts_site().serving(engine),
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
	with (
		parts_site().serving(engine),
		mock.patch.object(module, "webshop_get_product_filter_data", return_value={"exc": "Something"}),
	):
		assert module.get_product_filter_data({"search": "5512"}) == {"exc": "Something"}


def test_the_listing_asks_webshop_for_the_parts_the_item_index_finds_in_place_of_its_own_search(listing):
	module.get_product_filter_data({"search": "5512", "field_filters": {"brand": ["Acme"]}})

	asked = module.webshop_get_product_filter_data.call_args.args[0]
	assert asked["search"] is None
	assert asked["field_filters"] == {"brand": ["Acme"], "item_code": ["5512", "A-5512", "B-5512"]}


def test_a_search_with_a_finished_good_picked_lists_only_the_found_parts_that_fit_it(listing):
	with mock.patch.object(
		module.finished_good_filter,
		"scope",
		side_effect=lambda args: {**args, "field_filters": {"item_code": ["A-5512", "R-1"]}},
	):
		module.get_product_filter_data({"search": "5512"})

	asked = module.webshop_get_product_filter_data.call_args.args[0]
	assert asked["field_filters"] == {"item_code": ["A-5512"]}


def test_a_search_that_finds_no_part_fitting_the_finished_good_picked_lists_nothing(listing):
	with mock.patch.object(
		module.finished_good_filter,
		"scope",
		side_effect=lambda args: {**args, "field_filters": {"item_code": ["R-1"]}},
	):
		module.get_product_filter_data({"search": "5512"})

	asked = module.webshop_get_product_filter_data.call_args.args[0]
	assert asked["field_filters"] == {"item_code": [""]}


@pytest.mark.parametrize(("term", "built"), [("55", True), ("5512", False)])
def test_a_search_the_item_index_does_not_answer_lists_no_part(term, built):
	empty = {"items": [], "settings": {}, "items_count": 0}
	with (
		parts_site(built=built).serving(engine),
		mock.patch.object(module, "webshop_get_product_filter_data", return_value=empty) as webshop,
		mock.patch.object(module, "_listing_row", return_value={"item_code": "5512"}),
	):
		result = module.get_product_filter_data({"search": term})

	assert webshop.call_args.args[0]["field_filters"] == {"item_code": [""]}
	assert result["items"] == []


def drop_down(term, *, built=True):
	site = parts_site(built=built)
	for code, ranking in {"A-5512": 3, "5512": 1, "B-5512": 2, "R-1": 9}.items():
		site.add("Website Item", f"WEB-{code}", item_code=code, published=1, ranking=ranking)
	site.add("Website Item", "WEB-OLD", item_code="5512", published=0, ranking=8)
	with (
		site.serving(engine, module),
		mock.patch.object(module, "get_category_suggestions", return_value={"results": [{"name": "Belts"}]}),
	):
		return module.search(term)


def test_the_drop_down_shows_the_published_parts_the_item_index_finds_the_exact_part_first():
	result = drop_down("5512")

	assert codes(result["product_results"]) == ["5512", "A-5512", "B-5512"]
	assert result["category_results"] == [{"name": "Belts"}]


def test_the_drop_down_shows_a_published_template_by_the_start_of_its_code():
	site = parts_site()
	site.add("Item", "T-900", item_name="Treadmill", has_variants=1)
	site.add("Website Item", "WEB-T-900", item_code="T-900", published=1, ranking=1)
	with (
		site.serving(engine, module),
		mock.patch.object(module, "get_category_suggestions", return_value={}),
	):
		assert codes(module.search("T-90")["product_results"]) == ["T-900"]
		assert module.search("readmill")["product_results"] == []


def test_the_drop_down_shows_no_part_until_the_item_index_is_built():
	assert drop_down("5512", built=False)["product_results"] == []
