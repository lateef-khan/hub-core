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

# The app that replaces the framework's search_widget (Hub Core's search router, hooks.py override_whitelisted_methods).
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
	"""A stand-in for the framework's search_widget: rows whose first value is the name, found by the name or a search field."""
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
		frappe.throw.side_effect = ValueError
		frappe.get_hooks.return_value = {"frappe.desk.search.search_widget": [ROUTER]}
		frappe.get_attr.return_value = mock.Mock(side_effect=_search_widget)
		yield frappe


def _rows(answer):
	return [(r["name"], r["parent"], r["has_children"], r["pickable"]) for r in answer["rows"]]


def test_opening_the_box_reads_only_the_top_level_of_any_tree(frappe):
	answer = module.rows("Warehouse")

	assert _rows(answer) == [("All Warehouses", None, True, True)]
	assert answer["next"] is None


def test_filters_as_a_list_of_conditions_choose_the_rows_a_person_can_pick(frappe):
	under = module.rows("Warehouse", [["Warehouse", "company", "=", "Test Company"]], parent="All Warehouses")

	assert [(r["name"], r["pickable"]) for r in under["rows"]] == [
		("Stores", True),
		("Transit", False),
		("Returns", True),
	]


def test_each_row_carries_the_doctypes_title_and_disabled_rows_are_left_out(frappe):
	under = module.rows("Warehouse", parent="Stores")

	assert [(r["name"], r["title"]) for r in under["rows"]] == [("Bin 1", "Loading Dock")]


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


def test_opening_a_group_reads_the_rows_right_under_it(frappe):
	under = module.rows("Warehouse", parent="All Warehouses")

	assert [r["name"] for r in under["rows"]] == ["Stores", "Transit", "Returns"]
	assert under["next"] is None


def test_a_level_keeps_its_groups_for_the_way_down_and_drops_end_rows_the_filters_leave_out(frappe):
	under = module.rows("Warehouse", {"company": "Other Company"}, parent="All Warehouses")

	assert _rows(under) == [
		("Stores", "All Warehouses", True, False),
		("Transit", "All Warehouses", True, True),
	]


def test_a_level_comes_in_pages_and_says_when_there_is_more(frappe):
	with mock.patch.object(module, "PAGE_LENGTH", 2):
		first = module.rows("Warehouse", parent="All Warehouses")
		second = module.rows("Warehouse", parent="All Warehouses", start=2)

	assert ([r["name"] for r in first["rows"]], first["next"]) == (["Stores", "Transit"], 2)
	assert ([r["name"] for r in second["rows"]], second["next"]) == (["Returns"], None)


def test_the_next_page_starts_after_the_rows_read_not_the_rows_the_filters_kept(frappe):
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
