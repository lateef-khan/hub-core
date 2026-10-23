# License: MIT

from unittest import mock

from hub_erp.item_explorer import filters as module
from hub_erp.item_explorer.types.filters import Filters

FILTERABLE = ["item_code", "item_name", "dyaco_no"]


def parse(raw):
	with mock.patch.object(module, "frappe") as frappe:
		frappe.parse_json.side_effect = lambda value: (
			__import__("json").loads(value) if isinstance(value, str) else value
		)
		return module.parse_filters(raw, FILTERABLE)


def test_the_filters_come_from_json_text_or_a_dict_and_blanks_are_off():
	expected = Filters(bom="BOM-F63-002", item_group="Spare Parts", show_disabled=True)
	text = '{"bom": "BOM-F63-002", "item_group": " Spare Parts ", "show_disabled": 1, "warehouse": ""}'
	assert parse(text) == expected
	assert parse({"bom": "BOM-F63-002", "item_group": "Spare Parts", "show_disabled": "1"}) == expected


def test_the_bom_to_compare_with_and_show_unchanged_come_with_the_filters():
	found = parse({"bom": "BOM-F63-002", "compare_with": " BOM-F63-001 ", "show_unchanged": 1})
	assert found == Filters(bom="BOM-F63-002", compare_with="BOM-F63-001", show_unchanged=True)
	assert parse({"bom": "BOM-F63-002"}) == Filters(bom="BOM-F63-002")


def test_no_filters_at_all_is_an_empty_filter_bar():
	assert parse(None) == Filters()
	assert parse("") == Filters()


def test_the_text_under_a_column_heading_is_kept_trimmed_and_a_blank_one_is_not():
	found = parse({"columns": {"item_code": " BO ", "item_name": "", "dyaco_no": "53-31"}})
	assert found.columns == {"item_code": "BO", "dyaco_no": "53-31"}


def test_text_under_a_column_that_has_no_filter_box_is_ignored():
	found = parse({"columns": {"stock": "5", "item_group": "Spare Parts", "item_code": "BO"}})
	assert found.columns == {"item_code": "BO"}


def test_columns_that_are_not_a_dict_are_ignored():
	assert parse({"columns": "item_code"}).columns == {}
	assert parse({"columns": ["item_code"]}).columns == {}
