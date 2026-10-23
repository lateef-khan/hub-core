# License: MIT

from unittest import mock

from hub_erp.item_explorer import api as module
from hub_erp.item_explorer import filters as filter_bar
from hub_erp.item_explorer.types.filters import Filters
from hub_erp.item_explorer.types.page import Page
from hub_erp.item_explorer.types.row import Row


def row():
	return Row(key="item:BOLT", kind="item", indent=0, item_code="BOLT", line_values={"dyaco_no": "7"})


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
		mock.patch.object(filter_bar, "filterable_fields", return_value=["item_name"]),
		mock.patch.object(filter_bar, "frappe") as frappe,
	):
		frappe.parse_json.return_value = {"columns": {"item_name": "bolt"}, "warehouse": "Stores - TC"}
		settings.max_rows_per_call.return_value = 500
		warehouse.return_value.name = "Stores - TC"
		rows.page.return_value = Page(rows=[row()], total=41, next_start=1)
		found = module.get_page(
			'{"columns": {"item_name": "bolt"}, "warehouse": "Stores - TC"}', "0", "1", "item_name", "desc"
		)
	rows.page.assert_called_once_with(
		Filters(columns={"item_name": "bolt"}, warehouse="Stores - TC"), 0, "1", "item_name", "desc"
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
		mock.patch.object(filter_bar, "filterable_fields", return_value=[]),
		mock.patch.object(filter_bar, "frappe") as filter_frappe,
		mock.patch.object(module, "frappe") as frappe,
	):
		filter_frappe.parse_json.return_value = {"bom": "BOM-F63-002", "compare_with": "BOM-F63-001"}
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
		mock.patch.object(filter_bar, "filterable_fields", return_value=[]),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(filter_bar, "frappe") as filter_frappe,
	):
		frappe.parse_json.side_effect = lambda value: value if isinstance(value, dict) else {}
		filter_frappe.parse_json.side_effect = lambda value: value if isinstance(value, dict) else {}
		rows.children.return_value = [row()]
		found = module.get_children({"key": "bom:M/line:1", "item_code": "BOLT"}, "{}", "1")
		assert rows.children.call_args.kwargs == {"alternatives_only": True}
		module.get_children({"key": "bom:M/line:1", "item_code": "BOLT"}, "{}")
		assert rows.children.call_args.kwargs == {"alternatives_only": False}
	assert found[0]["item_code"] == "BOLT"


def test_get_files_checks_that_the_user_may_read_the_item_before_it_lists_its_files():
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(module, "items") as items:
		frappe.has_permission.side_effect = PermissionError
		try:
			module.get_files("BOLT")
		except PermissionError:
			pass
	items.read_item_files.assert_not_called()


def test_get_files_lists_the_files_of_the_item():
	with mock.patch.object(module, "frappe"), mock.patch.object(module, "items") as items:
		items.read_item_files.return_value = [{"url": "/files/a.pdf"}]
		assert module.get_files("BOLT") == [{"url": "/files/a.pdf"}]
	items.read_item_files.assert_called_once_with("BOLT")


def test_get_thumbnail_sends_nothing_to_a_user_who_may_not_read_the_file():
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(module, "thumbnails") as thumbnails:
		frappe.has_permission.side_effect = PermissionError
		try:
			module.get_thumbnail("f1")
		except PermissionError:
			pass
	thumbnails.private_thumbnail.assert_not_called()


def test_get_thumbnail_sends_the_private_small_file_inline(tmp_path):
	small = tmp_path / "abc_small.png"
	small.write_bytes(b"png bytes")
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(module, "thumbnails") as thumbnails:
		thumbnails.private_thumbnail.return_value = str(small)
		module.get_thumbnail("f1")
	frappe.has_permission.assert_called_once_with("File", "read", doc=frappe.get_doc.return_value, throw=True)
	response = frappe.local.response
	assert response.filecontent == b"png bytes"
	assert response.filename == "abc_small.png"
	assert response.type == "download"
	assert response.display_content_as == "inline"
