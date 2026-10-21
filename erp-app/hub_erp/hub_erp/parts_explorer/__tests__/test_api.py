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


def test_a_compare_page_sends_the_fields_of_the_bom_itself_that_differ_with_their_labels():
	with (
		mock.patch.object(module, "rows") as rows,
		mock.patch.object(module, "settings"),
		mock.patch.object(module, "resolve_warehouse", return_value=None),
		mock.patch.object(module, "_", side_effect=lambda text: f"<{text}>"),
		mock.patch.object(module.filter_bar, "extra_filters", return_value=[]),
		mock.patch.object(module, "frappe") as frappe,
	):
		frappe.parse_json.return_value = {"bom": "BOM-F63-002", "compare_with": "BOM-F63-001"}
		frappe.get_meta.return_value.get_label.return_value = "Quantity"
		rows.page.return_value = Page(
			rows=[row()], total=1, next_start=None, expanded=True, header=[("quantity", "1.000", "2.000")]
		)
		found = module.get_page("{}")
	assert found["header"] == [
		{"fieldname": "quantity", "label": "<Quantity>", "older": "1.000", "newer": "2.000"}
	]
	assert found["stock_warehouse"] == ""


def test_get_children_passes_the_alternatives_only_flag_of_the_row_it_opens():
	with (
		mock.patch.object(module, "rows") as rows,
		mock.patch.object(module.filter_bar, "extra_filters", return_value=[]),
		mock.patch.object(module.filter_bar, "frappe") as frappe,
	):
		frappe.parse_json.side_effect = lambda value: value if isinstance(value, dict) else {}
		rows.children.return_value = [row()]
		found = module.get_children({"key": "bom:M/line:1", "item_code": "BOLT"}, "{}", "1")
		assert rows.children.call_args.kwargs == {"alternatives_only": True}
		module.get_children({"key": "bom:M/line:1", "item_code": "BOLT"}, "{}")
		assert rows.children.call_args.kwargs == {"alternatives_only": False}
	assert found[0]["item_code"] == "BOLT"
