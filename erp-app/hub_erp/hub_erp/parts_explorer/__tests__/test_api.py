# License: MIT

from unittest import mock

from hub_erp.parts_explorer import api as module
from hub_erp.parts_explorer.types.filters import Filters
from hub_erp.parts_explorer.types.page import Page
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


def test_get_page_sends_the_page_with_its_totals_and_the_sites_limit():
	with (
		mock.patch.object(module, "rows") as rows,
		mock.patch.object(module, "settings") as settings,
		mock.patch.object(module, "resolve_warehouse") as warehouse,
		mock.patch.object(module.filter_bar, "extra_filters", return_value=[]),
		mock.patch.object(module.filter_bar, "frappe") as frappe,
	):
		frappe.parse_json.return_value = {"search": "bolt", "warehouse": "Stores - TC"}
		settings.max_rows_per_call.return_value = 500
		warehouse.return_value.name = "Stores - TC"
		rows.page.return_value = Page(rows=[row()], total=41, next_start=1)
		found = module.get_page(
			'{"search": "bolt", "warehouse": "Stores - TC"}', "0", "1", "item_name", "desc"
		)
	rows.page.assert_called_once_with(
		Filters(search="bolt", warehouse="Stores - TC"), [], 0, "1", "item_name", "desc"
	)
	warehouse.assert_called_once_with("Stores - TC")
	assert found["rows"][0]["item_code"] == "BOLT" and found["rows"][0]["has_children"] is False
	assert {
		key: found[key] for key in ("total", "next_start", "expanded", "max_page_length", "stock_warehouse")
	} == {
		"total": 41,
		"next_start": 1,
		"expanded": False,
		"max_page_length": 500,
		"stock_warehouse": "Stores - TC",
	}
