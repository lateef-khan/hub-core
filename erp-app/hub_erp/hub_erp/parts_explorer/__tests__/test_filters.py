# License: MIT

from unittest import mock

from hub_erp.parts_explorer import filters as module
from hub_erp.parts_explorer.types.filters import Filters


class WholeNumber:
	"""A filter another app adds: the value must be one of the comma-separated numbers of the line's `dyaco_no`."""

	fieldname = "dyaco_no"
	label = "Dyaco No."
	fieldtype = "Data"

	def matches(self, line, value):
		return value in [number.strip() for number in (line.get("dyaco_no") or "").split(",")]


def parse(raw, extra=()):
	with mock.patch.object(module, "frappe") as frappe:
		frappe.parse_json.side_effect = lambda value: (
			__import__("json").loads(value) if isinstance(value, str) else value
		)
		return module.parse_filters(raw, list(extra))


def test_the_filters_come_from_json_text_or_a_dict_and_blanks_are_off():
	expected = Filters(bom="BOM-F63-002", item_group="Spare Parts", search="bolt", show_disabled=True)
	text = '{"bom": "BOM-F63-002", "item_group": " Spare Parts ", "search": "bolt", "show_disabled": 1, "warehouse": ""}'
	assert parse(text) == expected
	assert (
		parse({"bom": "BOM-F63-002", "item_group": "Spare Parts", "search": "bolt", "show_disabled": "1"})
		== expected
	)


def test_the_bom_to_compare_with_and_show_unchanged_come_with_the_filters():
	found = parse({"bom": "BOM-F63-002", "compare_with": " BOM-F63-001 ", "show_unchanged": 1})
	assert found == Filters(bom="BOM-F63-002", compare_with="BOM-F63-001", show_unchanged=True)
	assert parse({"bom": "BOM-F63-002"}) == Filters(bom="BOM-F63-002")


def test_no_filters_at_all_is_an_empty_filter_bar():
	assert parse(None) == Filters()
	assert parse("") == Filters()


def test_the_value_of_a_filter_added_by_another_app_is_kept_and_a_blank_one_is_not():
	assert parse({"dyaco_no": "7"}, [WholeNumber()]).extra == {"dyaco_no": "7"}
	assert parse({"dyaco_no": ""}, [WholeNumber()]).extra == {}
	assert parse({"dyaco_no": "7"}).extra == {}


def test_a_line_must_pass_every_filter_another_app_added():
	extra = [WholeNumber()]
	filters = Filters(extra={"dyaco_no": "7"})
	assert module.line_matches(filters, {"dyaco_no": "53-31, 7"}, extra)
	assert not module.line_matches(filters, {"dyaco_no": "17"}, extra)
	assert not module.line_matches(filters, {"dyaco_no": None}, extra)
	assert module.line_matches(Filters(), {"dyaco_no": "17"}, extra)


def test_the_boot_gets_the_field_list_of_the_filters_of_other_apps():
	bootinfo = {}
	with mock.patch.object(module, "extra_filters", return_value=[WholeNumber()]):
		module.extend_boot(bootinfo)
	assert bootinfo[module.BOOT_KEY] == [
		{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": ""}
	]
