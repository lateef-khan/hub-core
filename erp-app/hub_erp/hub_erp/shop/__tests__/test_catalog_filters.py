# License: MIT

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import catalog_filters as module

BRAND = ["Item", "brand", "in", ["Spirit", "Xterra"]]


@pytest.fixture
def frappe_stand_ins():
	"""The framework's parts of the filters, as the app's `Item` is: it has a `brand` and no `species`."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.parse_json.side_effect = json.loads
		frappe.as_json.side_effect = lambda value, indent=None: json.dumps(value)
		frappe.throw.side_effect = RuntimeError
		frappe.model.default_fields = ("name", "creation", "modified")
		meta = {
			"Item": SimpleNamespace(
				has_field=lambda field: field == "brand",
				get_table_fields=lambda: [SimpleNamespace(options="Item Default")],
			),
			"Item Default": SimpleNamespace(has_field=lambda field: field == "company"),
		}
		frappe.get_meta.side_effect = lambda doctype: meta[doctype]
		yield frappe


def test_the_item_groups_of_a_row_are_its_lines_without_the_empty_ones():
	assert module.item_group_names(" Spare Parts \n\nBelts\n  \n") == ["Spare Parts", "Belts"]
	assert module.item_group_names(None) == []


@pytest.mark.parametrize("raw", [None, "", "[]"])
def test_no_filters_is_an_empty_list_that_saves_as_empty_text(frappe_stand_ins, raw):
	assert module.parse(raw) == []
	assert module.check(raw) == ""
	frappe_stand_ins.get_all.assert_not_called()


def test_the_filters_of_the_picker_keep_their_first_four_parts(frappe_stand_ins):
	saved = json.dumps(
		[[*BRAND, False], ["Item Default", "company", "=", "Sole"], ["Item", "creation", ">", "2026-01-01"]]
	)

	assert module.parse(saved) == [
		BRAND,
		["Item Default", "company", "=", "Sole"],
		["Item", "creation", ">", "2026-01-01"],
	]


@pytest.mark.parametrize(
	"raw",
	[
		'{"brand": "Spirit"}',
		"not json",
		'[["Item", "brand", "="]]',
		'[["Item", "species", "=", "Orca"]]',
		'[["Customer", "brand", "=", "Spirit"]]',
		'[["Item Default", "brand", "=", "Spirit"]]',
	],
)
def test_filters_that_item_cannot_use_are_refused(frappe_stand_ins, raw):
	frappe_stand_ins.parse_json.side_effect = lambda text: (
		json.loads(text) if text.startswith(("[", "{")) else (_ for _ in ()).throw(ValueError)
	)

	with pytest.raises(RuntimeError):
		module.parse(raw)


def test_a_filter_is_tried_on_item_when_it_is_checked(frappe_stand_ins):
	assert json.loads(module.check(json.dumps([BRAND]))) == [BRAND]
	assert frappe_stand_ins.get_all.call_args.args == ("Item",)
	assert frappe_stand_ins.get_all.call_args.kwargs["filters"] == [BRAND]


def test_filters_that_item_cannot_run_are_refused_when_checked(frappe_stand_ins):
	frappe_stand_ins.get_all.side_effect = ValueError("Invalid operator")

	with pytest.raises(RuntimeError):
		module.check(json.dumps([["Item", "brand", "eats", "Spirit"]]))


def test_the_parts_are_the_lines_of_the_boms_of_the_items_that_match_in_code_order(frappe_stand_ins):
	frappe_stand_ins.get_all.return_value = ["TM-2", "TM-1", "TM-2"]
	with mock.patch.object(
		module.finished_good_filter, "parts_on_boms_of", return_value={"P-1", "P-2"}
	) as parts:
		assert module.parts_of_items_matching([BRAND]) == {"P-1", "P-2"}

	parts.assert_called_once_with(["TM-1", "TM-2"])


def test_a_part_is_asked_about_through_the_boms_it_is_on_a_chunk_at_a_time(frappe_stand_ins):
	parents = [f"M-{number:04}" for number in range(2500)]
	frappe_stand_ins.get_all.side_effect = [[], [], ["M-2400"]]
	with (
		mock.patch.object(module.finished_good_filter, "parents_of_part", return_value=parents),
		mock.patch.object(module.finished_good_filter, "CHUNK", 1000),
	):
		assert module.is_part_of_items_matching([BRAND], "P-1") is True

	asked = [call.kwargs["filters"][-1][3] for call in frappe_stand_ins.get_all.call_args_list]
	assert [len(codes) for codes in asked] == [1000, 1000, 500]
	assert frappe_stand_ins.get_all.call_args.kwargs["filters"][:-1] == [BRAND]


def test_a_part_on_no_bom_is_not_a_part_of_any_matching_item(frappe_stand_ins):
	with mock.patch.object(module.finished_good_filter, "parents_of_part", return_value=[]):
		assert module.is_part_of_items_matching([BRAND], "P-1") is False

	frappe_stand_ins.get_all.assert_not_called()


def test_one_item_matches_when_the_filters_find_it(frappe_stand_ins):
	frappe_stand_ins.get_all.return_value = ["TM-1"]

	assert module.item_matches([BRAND], "TM-1") is True
	assert frappe_stand_ins.get_all.call_args.kwargs["filters"] == [BRAND, ["Item", "name", "=", "TM-1"]]

	frappe_stand_ins.get_all.return_value = []

	assert module.item_matches([BRAND], "TM-1") is False
	assert module.item_matches([], "TM-1") is True
