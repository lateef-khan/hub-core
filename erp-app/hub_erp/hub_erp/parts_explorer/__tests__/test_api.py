# License: MIT

from unittest import mock

from hub_erp.parts_explorer import api as module
from hub_erp.parts_explorer.types.filters import Filters
from hub_erp.parts_explorer.types.row import Row


def row():
	return Row(key="item:BOLT", kind="item", indent=0, item_code="BOLT", line_values={"dyaco_no": "7"})


def test_get_rows_sends_each_row_as_a_dict_with_the_list_view_values_among_its_fields():
	with (
		mock.patch.object(module, "rows") as rows,
		mock.patch.object(module.filter_bar, "extra_filters", return_value=[]),
		mock.patch.object(module.filter_bar, "frappe") as frappe,
	):
		frappe.parse_json.return_value = {"item_group": "Fasteners"}
		rows.build.return_value = [row()]
		found = module.get_rows('{"item_group": "Fasteners"}', on_demand="1")
	rows.build.assert_called_once_with(Filters(item_group="Fasteners"), [], True)
	assert found[0]["item_code"] == "BOLT" and found[0]["dyaco_no"] == "7"


def test_the_bom_picker_checks_access_before_it_searches():
	with mock.patch.object(module, "rows") as rows, mock.patch.object(module, "boms") as boms:
		rows.check_access.side_effect = PermissionError
		try:
			module.search_boms("BOM", "F63", "name", 0, 20)
		except PermissionError:
			pass
	boms.search_boms.assert_not_called()


def test_the_previous_version_is_asked_of_the_compare_after_the_access_check():
	with mock.patch.object(module, "rows") as rows, mock.patch.object(module, "compare") as compare:
		compare.previous_version.return_value = "BOM-F63-001"
		assert module.previous_bom("BOM-F63-002") == "BOM-F63-001"
	rows.check_access.assert_called_once_with("BOM-F63-002")


def test_no_previous_version_is_not_asked_for_when_the_user_may_not_read_the_bom():
	with mock.patch.object(module, "rows") as rows, mock.patch.object(module, "compare") as compare:
		rows.check_access.side_effect = PermissionError
		try:
			module.previous_bom("BOM-F63-002")
		except PermissionError:
			pass
	compare.previous_version.assert_not_called()
