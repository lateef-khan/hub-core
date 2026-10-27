# License: MIT

import json
from typing import ClassVar
from unittest import mock

import pytest

from hub_erp.shop import finished_good_filter as module
from hub_erp.shop import search


class Spirit:
	label = "Find parts for your finished good"
	levels = ("brand", "item_group")
	filters: ClassVar[dict] = {"disabled": 0}


class Query:
	"""A query that answers any builder call with itself, remembers the limit and the offset, and runs to the rows."""

	def __init__(self, rows):
		self.rows = rows
		self.limit_value = None
		self.offset_value = None

	def __getattr__(self, name):
		return lambda *_args, **_kwargs: self

	def limit(self, value):
		self.limit_value = value
		return self

	def offset(self, value):
		self.offset_value = value
		return self

	def run(self, **_kwargs):
		return self.rows


@pytest.fixture(autouse=True)
def frappe_stand_ins():
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "cint", side_effect=lambda value: int(value or 0)),
		mock.patch.object(module.frappe, "parse_json", side_effect=json.loads),
	):
		yield


@pytest.fixture
def spirit():
	with mock.patch.object(module, "finished_good_setup", return_value=Spirit):
		yield Spirit


def with_rows(rows):
	query = Query(rows)
	return query, mock.patch.object(module, "_finished_goods", return_value=(mock.MagicMock(), query))


def finished_good_row(code, name, brand="Sole", group="Treadmills"):
	return {"value": code, "label": name, "level_0": brand, "level_1": group}


def test_the_last_app_that_names_a_finished_good_filter_wins():
	first, second = object(), object()
	with (
		mock.patch.object(module.finished_good_settings, "settings_setup", return_value=None),
		mock.patch.object(module, "hook_functions", return_value=[first, second]) as found,
	):
		assert module.finished_good_setup() is second
	found.assert_called_once_with("hub_erp_shop_finished_good_filter")


def test_no_app_naming_a_finished_good_filter_means_no_setup():
	with (
		mock.patch.object(module.finished_good_settings, "settings_setup", return_value=None),
		mock.patch.object(module, "hook_functions", return_value=[]),
	):
		assert module.finished_good_setup() is None


def test_the_settings_page_wins_over_the_hook_when_it_is_enabled():
	page = object()
	with (
		mock.patch.object(module.finished_good_settings, "settings_setup", return_value=page),
		mock.patch.object(module, "hook_functions", return_value=[object()]) as found,
	):
		assert module.finished_good_setup() is page
	found.assert_not_called()


def test_the_tree_is_off_when_no_app_names_one():
	with mock.patch.object(module, "finished_good_setup", return_value=None):
		assert module.get_finished_good_nodes() == {"enabled": False}
		assert module.get_finished_good_names('["A"]') == []
		assert module.get_finished_goods_for_part("P-1") == {"total": 0, "nodes": [], "has_more": False}


def test_the_top_of_the_tree_is_the_groups_of_the_first_level_with_their_finished_good_counts(spirit):
	groups = [{"value": "Sole", "count": 123}, {"value": "Spirit", "count": 350}]
	_query, patched = with_rows(groups)
	with patched:
		answer = module.get_finished_good_nodes()
	assert answer == {
		"enabled": True,
		"label": "Find parts for your finished good",
		"levels": ["brand", "item_group"],
		"path": [],
		"kind": "groups",
		"nodes": groups,
		"has_more": False,
	}


def test_one_level_down_is_still_a_list_of_groups(spirit):
	_query, patched = with_rows([{"value": "Treadmills", "count": 59}])
	with patched:
		answer = module.get_finished_good_nodes('["Sole"]')
	assert (answer["kind"], answer["path"]) == ("groups", ["Sole"])


def test_the_last_level_is_a_page_of_finished_goods_with_the_tree_path_of_each(spirit):
	_query, patched = with_rows(
		[finished_good_row("563822", "F63"), finished_good_row("X-1", "No type", brand="", group="")]
	)
	with patched:
		answer = module.get_finished_good_nodes('["Sole", "Treadmills"]')
	assert answer["kind"] == "finished_goods"
	assert [(node["value"], node["label"], node["group"]) for node in answer["nodes"]] == [
		("563822", "F63", "Sole > Treadmills"),
		("X-1", "No type", "- > -"),
	]
	assert answer["has_more"] is False


def test_a_path_longer_than_the_tree_is_cut_to_the_levels(spirit):
	_query, patched = with_rows([])
	with patched:
		assert module.get_finished_good_nodes('["Sole", "Treadmills", "F63"]')["path"] == [
			"Sole",
			"Treadmills",
		]


@pytest.mark.parametrize("path", ['"Sole"', "{}", "5", None, ""])
def test_a_path_that_is_not_a_list_is_the_top_of_the_tree(spirit, path):
	_query, patched = with_rows([])
	with patched:
		assert module.get_finished_good_nodes(path)["path"] == []


def test_a_page_has_fifty_finished_goods_and_says_when_there_are_more(spirit):
	rows = [finished_good_row(f"M-{n}", f"Finished Good {n}") for n in range(51)]
	query, patched = with_rows(rows)
	with patched:
		answer = module.get_finished_good_nodes('["Sole", "Treadmills"]', start=50)
	assert len(answer["nodes"]) == 50
	assert answer["has_more"] is True
	# One more than a page is asked for, to know whether a next page exists; start is the offset.
	assert (query.limit_value, query.offset_value) == (51, 50)


def test_the_last_page_says_there_is_no_more(spirit):
	_query, patched = with_rows([finished_good_row(f"M-{n}", f"Finished Good {n}") for n in range(50)])
	with patched:
		answer = module.get_finished_good_nodes('["Sole", "Treadmills"]')
	assert (len(answer["nodes"]), answer["has_more"]) == (50, False)


def test_a_negative_start_is_the_first_page(spirit):
	query, patched = with_rows([])
	with patched:
		module.get_finished_good_nodes('["Sole", "Treadmills"]', start=-20)
	assert query.offset_value == 0


def test_a_find_across_the_whole_tree_lists_finished_goods_at_the_top_level(spirit):
	_query, patched = with_rows([finished_good_row("563822", "F63")])
	with patched:
		answer = module.get_finished_good_nodes(None, query="F63")
	assert (answer["kind"], answer["path"]) == ("finished_goods", [])
	assert answer["nodes"][0]["group"] == "Sole > Treadmills"


@pytest.mark.parametrize(
	("term", "like"),
	[("F63", "%F63%"), ("  F63 ", "%F63%"), ("100%", "%100\\%%"), ("a_b", "%a\\_b%"), ("a\\b", "%a\\\\b%")],
)
def test_the_find_text_is_taken_literally_in_like(term, like):
	assert module._like(term) == like


def test_the_chips_ask_for_at_most_a_hundred_finished_goods(spirit):
	item = mock.MagicMock()
	with mock.patch.object(
		module, "_finished_goods", return_value=(item, Query([{"value": "M-0", "label": "Zero"}]))
	):
		names = module.get_finished_good_names(json.dumps([f"M-{n}" for n in range(150)]))
	assert names == [{"value": "M-0", "label": "Zero"}]
	assert item.name.isin.call_args.args[0] == [f"M-{n}" for n in range(100)]


def test_the_finished_goods_in_scope_are_the_codes_the_tree_lists_with_their_names(spirit):
	item = mock.MagicMock()
	with mock.patch.object(
		module, "_finished_goods", return_value=(item, Query([{"value": "563822", "label": "F63 Treadmill"}]))
	):
		found = module.finished_goods_in_scope(spirit, ["563822", "TEST-RIG", "563822", ""])
	assert found == {"563822": "F63 Treadmill"}
	assert item.name.isin.call_args.args[0] == ["563822", "TEST-RIG"]


def test_the_fits_list_of_a_part_that_is_not_published_is_empty(spirit):
	with mock.patch.object(module.frappe.db, "exists", return_value=False):
		assert module.get_finished_goods_for_part("P-1") == {"total": 0, "nodes": [], "has_more": False}


def test_the_fits_list_of_a_published_part_has_the_total_and_a_page_of_finished_goods(spirit):
	rows = [finished_good_row("563822", "F63"), finished_good_row("563286", "F63", group="Ellipticals")]
	# The total is read as `run()[0][0]`: a count query answers one row with one column. Then comes the page.
	answers = iter([[(328,)], rows])
	query = Query(None)
	query.run = lambda **_kwargs: next(answers)
	with (
		mock.patch.object(module.frappe.db, "exists", return_value=True),
		mock.patch.object(module, "_finished_goods", return_value=(mock.MagicMock(), query)),
	):
		answer = module.get_finished_goods_for_part("P-1")
	assert answer["total"] == 328
	assert [node["group"] for node in answer["nodes"]] == ["Sole > Treadmills", "Sole > Ellipticals"]
	assert answer["has_more"] is False


# --- the app's filters: a value is "equals", a list is "any of these" -----------------------------------------------


class Column:
	"""A column that answers `==` and `isin` with a description of the condition, so a test can read it."""

	def __init__(self, name):
		self.name = name

	def __eq__(self, value):
		return ("=", self.name, value)

	def isin(self, values):
		return ("in", self.name, values)


class Filtering(Query):
	"""A query that also remembers every condition it was given."""

	def __init__(self):
		super().__init__([])
		self.conditions = []

	def where(self, condition):
		self.conditions.append(condition)
		return self


@pytest.fixture
def columns():
	"""`Field` makes the described columns, and the Item has a `name` column of the same kind."""
	item = mock.MagicMock()
	item.name = Column("name")
	with mock.patch.object(module, "Field", side_effect=lambda name, table=None: Column(name)):
		yield item


def finished_good_filters(item, filters):
	"""The conditions `_finished_goods` adds for an app's filters, after its own three on the BOM."""
	query = Filtering()
	with mock.patch.object(module.frappe, "qb") as qb:
		qb.DocType.return_value = item
		qb.from_.return_value = query
		module._finished_goods(SimpleSetup(filters))
	return query.conditions[1:]


class SimpleSetup:
	def __init__(self, filters):
		self.filters = filters


def test_a_single_value_in_the_filters_means_equals(columns):
	assert finished_good_filters(columns, {"disabled": 0}) == [("=", "disabled", 0)]


def test_a_list_in_the_filters_means_any_of_the_values(columns):
	assert finished_good_filters(columns, {"disabled": 0, "brand": ["Spirit", "Sole", "Xterra"]}) == [
		("=", "disabled", 0),
		("in", "brand", ["Spirit", "Sole", "Xterra"]),
	]


@pytest.mark.parametrize("values", [("Sole", "Spirit"), {"Sole"}, frozenset({"Sole"})])
def test_a_tuple_or_a_set_is_a_list_of_values_too(columns, values):
	[condition] = finished_good_filters(columns, {"brand": values})
	assert condition[:2] == ("in", "brand")
	assert sorted(condition[2]) == sorted(values)


def test_a_list_with_one_value_is_any_of_that_one(columns):
	assert finished_good_filters(columns, {"brand": ["Sole"]}) == [("in", "brand", ["Sole"])]


def test_an_empty_list_lets_no_finished_good_pass_and_never_makes_an_empty_in(columns):
	assert finished_good_filters(columns, {"brand": []}) == [("=", "name", module.NO_PART)]


def test_no_filters_add_no_condition(columns):
	assert finished_good_filters(columns, {}) == []
	assert finished_good_filters(columns, None) == []


def test_the_parts_of_a_pick_are_read_through_the_same_finished_good_filters():
	item, query = mock.MagicMock(), Query(["P-1"])
	setup = SimpleSetup({"brand": ["Sole"]})
	with mock.patch.object(module, "_finished_goods", return_value=(item, query)) as finished_goods:
		assert module.parts_fitting(setup, ["M-1", "M-2"]) == ["P-1"]
	finished_goods.assert_called_once_with(setup)
	item.name.isin.assert_called_once_with(["M-1", "M-2"])


# --- scope: the picked finished goods become a filter on Webshop's own listing call -------------------------------------


@pytest.fixture
def fitting():
	"""M-1 holds P-1, P-2 and P-3; M-2 holds P-3 and P-4. Every other finished good holds nothing."""
	table = {"M-1": ["P-1", "P-2", "P-3"], "M-2": ["P-3", "P-4"]}

	def parts(_setup, finished_goods):
		return sorted({part for finished_good in finished_goods for part in table.get(finished_good, [])})

	with mock.patch.object(module, "parts_fitting", side_effect=parts) as patched:
		yield patched


def test_a_picked_finished_good_becomes_the_item_codes_that_fit_it(spirit, fitting):
	args = {"search": "belt", "start": 24, "field_filters": {"finished_good": ["M-1"]}}
	assert module.scope(args) == {
		"search": "belt",
		"start": 24,
		"field_filters": {"item_code": ["P-1", "P-2", "P-3"]},
	}


def test_two_finished_goods_list_the_parts_of_both_once(spirit, fitting):
	args = {"field_filters": {"finished_good": ["M-1", "M-2"]}}
	assert module.scope(args)["field_filters"] == {"item_code": ["P-1", "P-2", "P-3", "P-4"]}


def test_other_filters_stay_beside_the_finished_good_pick(spirit, fitting):
	args = {
		"field_filters": {"finished_good": ["M-2"], "brand": ["Acme"]},
		"attribute_filters": {"Color": ["Red"]},
	}
	result = module.scope(args)
	assert result["field_filters"] == {"brand": ["Acme"], "item_code": ["P-3", "P-4"]}
	assert result["attribute_filters"] == {"Color": ["Red"]}


def test_an_item_code_filter_that_was_already_there_narrows_the_finished_goods_parts(spirit, fitting):
	args = {"field_filters": {"finished_good": ["M-1"], "item_code": ["P-2", "P-4"]}}
	assert module.scope(args)["field_filters"]["item_code"] == ["P-2"]


def test_a_pick_with_no_part_on_it_lists_nothing_and_not_everything(spirit, fitting):
	result = module.scope({"field_filters": {"finished_good": ["NO-SUCH-FINISHED_GOOD"]}})
	assert result["field_filters"] == {"item_code": [module.NO_PART]}


def test_the_argument_that_was_sent_is_not_changed(spirit, fitting):
	args = {"field_filters": {"finished_good": ["M-1"]}}
	module.scope(args)
	assert args == {"field_filters": {"finished_good": ["M-1"]}}


def test_a_hundred_finished_goods_at_most_are_read(spirit, fitting):
	module.scope({"field_filters": {"finished_good": [f"M-{n}" for n in range(150)]}})
	assert len(fitting.call_args.args[1]) == 100


def test_one_finished_good_sent_as_text_is_one_finished_good(spirit, fitting):
	assert module.scope({"field_filters": {"finished_good": "M-2"}})["field_filters"] == {
		"item_code": ["P-3", "P-4"]
	}


def test_an_empty_pick_is_no_pick_and_the_key_is_dropped(spirit, fitting):
	result = module.scope({"field_filters": {"finished_good": [], "brand": ["Acme"]}})
	assert result["field_filters"] == {"brand": ["Acme"]}
	fitting.assert_not_called()


@pytest.mark.parametrize(
	"args", [{}, {"search": "belt"}, {"field_filters": None}, {"field_filters": {"brand": ["A"]}}]
)
def test_arguments_with_no_finished_good_pick_come_back_as_they_are(spirit, fitting, args):
	assert module.scope(args) is args
	fitting.assert_not_called()


def test_without_a_finished_good_filter_the_arguments_come_back_as_they_are(fitting):
	args = {"field_filters": {"finished_good": ["M-1"]}}
	with mock.patch.object(module, "finished_good_setup", return_value=None):
		assert module.scope(args) is args
	fitting.assert_not_called()


# --- the listing call: the pick goes in, the count comes out ---------------------------------------------------


@pytest.fixture
def webshop():
	page = {"items": [{"item_code": f"P-{n}"} for n in range(24)], "settings": {}, "items_count": 169}
	with mock.patch.object(search, "webshop_get_product_filter_data", return_value=page) as patched:
		yield patched


def test_the_listing_call_gives_webshop_the_parts_that_fit_the_finished_good(spirit, webshop):
	with mock.patch.object(module, "scope", side_effect=lambda args: {**args, "scoped": True}) as scoped:
		search.get_product_filter_data(json.dumps({"field_filters": {"finished_good": ["M-1"]}}))
	scoped.assert_called_once_with({"field_filters": {"finished_good": ["M-1"]}})
	assert webshop.call_args.args[0]["scoped"] is True


def test_total_count_on_page_one_is_the_parts_still_to_come(spirit, webshop):
	assert search.get_product_filter_data({})["total_count"] == 169


def test_total_count_on_a_later_page_adds_the_parts_before_it(spirit, webshop):
	# Webshop counts from the page on: 169 left after the first 48 is 217 parts.
	assert search.get_product_filter_data({"start": 48})["total_count"] == 217


def test_total_count_after_a_new_filter_starts_at_page_one(spirit, webshop):
	# A tick sends start of the old page but `from_filters`: Webshop lists from the first part.
	assert search.get_product_filter_data({"start": 48, "from_filters": True})["total_count"] == 169


def test_total_count_is_there_with_a_search_term_too(spirit, webshop):
	with mock.patch.object(search, "_listing_row", return_value=None):
		assert search.get_product_filter_data({"search": "belt"})["total_count"] == 169


@pytest.fixture
def exact_part():
	"""The published part 12 exists, and Webshop's own query builds its listing row."""
	with (
		mock.patch.object(search, "_published_code", side_effect=lambda term: "12" if term == "12" else None),
		mock.patch.object(search, "_listing_row", return_value={"item_code": "12"}),
	):
		yield


def hits(*numbers):
	return [{"item_code": f"A-{n}12"} for n in numbers]


@pytest.mark.parametrize(
	("items", "items_count", "args", "total"),
	[
		# Part 12 is hit number 40 of 100: page one puts it in front, page two drops it. Both count 100.
		(hits(*range(24)), 100, {"search": "12"}, 100),
		(
			[*hits(*range(15)), {"item_code": "12"}, *hits(*range(15, 23))],
			76,
			{"search": "12", "start": 24},
			100,
		),
		(hits(*range(24)), 100, {"search": "12", "start": 48, "from_filters": True}, 100),
		# Webshop counts fewer parts than the page shows: the count is never smaller than the cards.
		([], 0, {"search": "12"}, 1),
		(hits(1, 2), 1, {"search": "12", "start": 24}, 26),
	],
)
def test_total_count_is_the_parts_the_search_has_with_the_exact_part_once(
	spirit, webshop, exact_part, items, items_count, args, total
):
	webshop.return_value = {"items": items, "settings": {}, "items_count": items_count}
	result = search.get_product_filter_data(args)
	assert result["total_count"] == total


@pytest.mark.parametrize("args", [{}, {"start": 48}, {"field_filters": {"finished_good": ["M-1"]}}])
def test_without_a_finished_good_filter_the_listing_is_what_webshop_answers(webshop, args):
	with mock.patch.object(module, "finished_good_setup", return_value=None):
		result = search.get_product_filter_data(args)
	assert result == webshop.return_value
	assert webshop.call_args.args[0] == args


def test_the_parts_on_the_boms_of_items_are_read_a_chunk_of_codes_at_a_time_and_joined():
	chunks = []

	class Chunked(Query):
		def where(self, condition):
			chunks.append(condition)
			return self

	rows = [["P-1", "P-2"], ["P-2", "P-3"], ["P-4"]]
	query = Chunked(None)
	query.run = lambda **_kwargs: rows.pop(0)
	bom = mock.MagicMock()
	with (
		mock.patch.object(module, "_default_bom_lines", return_value=(bom, mock.MagicMock(), query)),
		mock.patch.object(module, "CHUNK", 2),
	):
		parts = module.parts_on_boms_of(["A", "B", "C", "D", "E"])

	assert parts == {"P-1", "P-2", "P-3", "P-4"}
	assert [call.args[0] for call in bom.item.isin.call_args_list] == [["A", "B"], ["C", "D"], ["E"]]
