# License: MIT

import fnmatch
from unittest import mock

import pytest

from hub_erp.tree_picker import api as module

# A Warehouse tree, as the nested set stores it. `company` stands for any field a form's set_query filters on, and
# `label` for the DocType's title field.
#   All Warehouses
#     Stores (Test Company)        Bin 1 (Test Company), Bin 2 (Other Company, disabled)
#     Transit (Other Company)      Truck 1 (Other Company)
TABLE = [
	{"name": "All Warehouses", "parent_warehouse": None, "lft": 1, "rgt": 14, "company": None, "disabled": 0},
	{
		"name": "Stores",
		"parent_warehouse": "All Warehouses",
		"lft": 2,
		"rgt": 7,
		"company": "Test Company",
		"disabled": 0,
	},
	{
		"name": "Bin 1",
		"parent_warehouse": "Stores",
		"lft": 3,
		"rgt": 4,
		"company": "Test Company",
		"disabled": 0,
	},
	{
		"name": "Bin 2",
		"parent_warehouse": "Stores",
		"lft": 5,
		"rgt": 6,
		"company": "Other Company",
		"disabled": 1,
	},
	{
		"name": "Transit",
		"parent_warehouse": "All Warehouses",
		"lft": 8,
		"rgt": 11,
		"company": "Other Company",
		"disabled": 0,
	},
	{
		"name": "Truck 1",
		"parent_warehouse": "Transit",
		"lft": 9,
		"rgt": 10,
		"company": "Other Company",
		"disabled": 0,
	},
	{
		"name": "Returns",
		"parent_warehouse": "All Warehouses",
		"lft": 12,
		"rgt": 13,
		"company": "Test Company",
		"disabled": 0,
	},
]
for record in TABLE:
	record["label"] = {"Bin 1": "Loading Dock", "Truck 1": "Van of the north route"}.get(record["name"])

# The app that replaces Frappe's search_widget (Hub Core's search router, hooks.py override_whitelisted_methods).
ROUTER = "hub_erp.search.router.search_widget"


def _passes(record, condition):
	field, operator, value = condition[-3:]
	have = record.get(field)
	if operator == "=":
		return have == value
	if operator == "!=":
		return have != value
	if operator == "in":
		return have in value
	if operator == "like":
		return fnmatch.fnmatch((have or "").lower(), value.replace("%", "*").lower())
	if operator == "is":
		return (have in (None, "")) == (value == "not set")
	raise AssertionError(f"the fake does not know {operator}")


def _get_list(doctype, filters=(), fields=(), order_by=None, limit_start=0, limit_page_length=20, **_kwargs):
	"""A stand-in for frappe.get_list on TABLE: the filters, the order by `lft`, and the page."""
	assert doctype == "Warehouse" and order_by == "lft asc"
	found = [record for record in TABLE if all(_passes(record, condition) for condition in filters)]
	found = found[limit_start : limit_start + limit_page_length] if limit_page_length else found[limit_start:]
	with_title = "label as title" in fields
	return [
		{"name": r["name"], "parent": r["parent_warehouse"], "lft": r["lft"], "rgt": r["rgt"]}
		| ({"title": r["label"]} if with_title else {})
		for r in found
	]


def _search_widget(doctype, txt, filters=None, page_length=10, **_kwargs):
	"""A stand-in for Frappe's search_widget: rows whose first value is the name, found by the name or a search field."""
	found = [
		r for r in TABLE if txt.lower() in r["name"].lower() or txt.lower() in (r["label"] or "").lower()
	]
	return [[r["name"], r["label"]] for r in found if not r["disabled"]][:page_length]


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		meta = frappe.get_meta.return_value
		meta.is_tree = 1
		meta.get.return_value = None
		meta.title_field = "label"
		meta.has_field.side_effect = lambda fieldname: fieldname in ("disabled", "label")
		frappe.scrub.side_effect = lambda name: name.lower().replace(" ", "_")
		frappe.parse_json.side_effect = lambda value: value
		frappe.get_list.side_effect = _get_list
		frappe.db.count.return_value = len(TABLE)
		frappe.throw.side_effect = ValueError
		frappe.get_hooks.return_value = {"frappe.desk.search.search_widget": [ROUTER]}
		frappe.get_attr.return_value = mock.Mock(side_effect=_search_widget)
		yield frappe


def _rows(answer):
	return [(r["name"], r["parent"], r["has_children"], r["pickable"]) for r in answer["rows"]]


def test_a_small_tree_comes_whole_in_tree_order_with_disabled_rows_left_out(frappe):
	answer = module.rows("Warehouse")

	assert answer["complete"] is True
	assert _rows(answer) == [
		("All Warehouses", None, True, True),
		("Stores", "All Warehouses", True, True),
		("Bin 1", "Stores", False, True),
		("Transit", "All Warehouses", True, True),
		("Truck 1", "Transit", False, True),
		("Returns", "All Warehouses", False, True),
	]


def test_the_fields_filters_choose_the_rows_and_the_groups_above_them_come_too_but_cannot_be_picked(frappe):
	answer = module.rows("Warehouse", {"company": "Test Company"})

	assert _rows(answer) == [
		("All Warehouses", None, True, False),
		("Stores", "All Warehouses", True, True),
		("Bin 1", "Stores", False, True),
		("Returns", "All Warehouses", False, True),
	]


def test_filters_as_a_list_of_conditions_work_the_same(frappe):
	answer = module.rows("Warehouse", [["Warehouse", "company", "=", "Test Company"]])

	assert [r["name"] for r in answer["rows"] if r["pickable"]] == ["Stores", "Bin 1", "Returns"]


def test_each_row_carries_the_doctypes_title(frappe):
	answer = module.rows("Warehouse")

	assert {r["name"]: r["title"] for r in answer["rows"] if r["title"]} == {
		"Bin 1": "Loading Dock",
		"Truck 1": "Van of the north route",
	}


def test_a_search_finds_what_the_link_boxs_own_search_finds_with_the_groups_above_and_marks_the_matches(
	frappe,
):
	answer = module.rows("Warehouse", txt="north route")

	assert [(r["name"], r["match"], r["pickable"]) for r in answer["rows"]] == [
		("All Warehouses", False, True),
		("Transit", False, True),
		("Truck 1", True, True),
	]


def test_a_search_asks_the_search_that_replaces_frappes_own_with_the_fields_filters(frappe):
	filters = {"company": "Test Company", "include_disabled": 1}

	module.rows("Warehouse", filters, reference_doctype="Stock Entry", txt="dock")

	frappe.get_attr.assert_called_once_with(ROUTER)
	assert frappe.get_attr.return_value.call_args.kwargs == {
		"doctype": "Warehouse",
		"txt": "dock",
		"filters": {"company": "Test Company", "include_disabled": 1},
		"page_length": module.SEARCH_LIMIT,
		"reference_doctype": "Stock Entry",
	}


def test_with_no_app_replacing_it_a_search_asks_frappes_own(frappe):
	frappe.get_hooks.return_value = {}

	module.rows("Warehouse", txt="dock")

	frappe.get_attr.assert_called_once_with("frappe.desk.search.search_widget")


def test_a_big_tree_sends_one_level_at_a_time(frappe):
	frappe.db.count.return_value = module.LOAD_WHOLE_LIMIT + 1

	top = module.rows("Warehouse")
	under = module.rows("Warehouse", parent="All Warehouses")

	assert top["complete"] is False
	assert _rows(top) == [("All Warehouses", None, True, True)]
	assert [r["name"] for r in under["rows"]] == ["Stores", "Transit", "Returns"]
	assert under["next"] is None


def test_a_big_trees_level_keeps_its_groups_for_the_way_down_and_drops_end_rows_the_filters_leave_out(frappe):
	frappe.db.count.return_value = module.LOAD_WHOLE_LIMIT + 1

	under = module.rows("Warehouse", {"company": "Other Company"}, parent="All Warehouses")

	assert _rows(under) == [
		("Stores", "All Warehouses", True, False),
		("Transit", "All Warehouses", True, True),
	]


def test_a_big_trees_level_comes_in_pages_and_says_when_there_is_more(frappe):
	frappe.db.count.return_value = module.LOAD_WHOLE_LIMIT + 1

	with mock.patch.object(module, "PAGE_LENGTH", 2):
		first = module.rows("Warehouse", parent="All Warehouses")
		second = module.rows("Warehouse", parent="All Warehouses", start=2)

	assert ([r["name"] for r in first["rows"]], first["next"]) == (["Stores", "Transit"], 2)
	assert ([r["name"] for r in second["rows"]], second["next"]) == (["Returns"], None)


def test_a_big_trees_next_page_starts_after_the_rows_read_not_the_rows_the_filters_kept(frappe):
	frappe.db.count.return_value = module.LOAD_WHOLE_LIMIT + 1

	# Under Stores: Bin 1 (Test Company), then Bin 2 (Other Company, disabled). The filters keep neither.
	with mock.patch.object(module, "PAGE_LENGTH", 1):
		first = module.rows("Warehouse", {"company": "Other Company"}, parent="Stores")
		second = module.rows("Warehouse", {"company": "Other Company"}, parent="Stores", start=first["next"])

	assert (first["rows"], first["next"]) == ([], 1)
	assert (second["rows"], second["next"]) == ([], None)


def test_a_list_that_is_not_a_tree_is_refused(frappe):
	frappe.get_meta.return_value.is_tree = 0

	with pytest.raises(ValueError):
		module.rows("Customer")
