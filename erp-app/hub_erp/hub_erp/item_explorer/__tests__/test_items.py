# License: MIT

from unittest import mock

import pytest

from hub_erp.item_explorer import items as module
from hub_erp.item_explorer.types.item_info import ItemInfo


def item(**values):
	return ItemInfo(
		**{
			"name": "BOLT",
			"item_name": "Bolt M8",
			"item_group": "Fasteners",
			"stock_uom": "Nos",
			"brand": "",
			"disabled": False,
			"image": "",
			**values,
		}
	)


def test_alternatives_of_each_part_are_listed_once_and_sorted():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.sql.return_value = [
			{"item_code": "BOLT", "alternative": "BOLT-ZN"},
			{"item_code": "BOLT", "alternative": "BOLT-SS"},
			{"item_code": "BOLT", "alternative": "BOLT-SS"},
			{"item_code": "BOLT-SS", "alternative": "BOLT"},
		]
		found = module.read_alternatives(["BOLT", "BOLT-SS"], show_disabled=False)
	assert found == {"BOLT": ["BOLT-SS", "BOLT-ZN"], "BOLT-SS": ["BOLT"]}
	assert frappe.db.sql.call_args.args[1]["show_disabled"] == 0


def attached(**values):
	return {"attached_to_name": "BOLT", "file_name": None, "thumbnail_url": None, **values}


def test_attachments_are_the_files_plus_an_image_that_is_not_one_of_them():
	files = [
		attached(file_url="/files/bolt.png", file_name="bolt.png"),
		attached(file_url="/files/drawing.pdf", file_name="drawing.pdf"),
		attached(attached_to_name="NUT", file_url="/files/nut.pdf", file_name="nut.pdf"),
	]
	parts = {
		# the image is an attached file: not counted twice
		"BOLT": item(name="BOLT", image="/files/bolt.png"),
		# a link, not a file: counts
		"NUT": item(name="NUT", image="https://example.com/nut.png"),
		"WASHER": item(name="WASHER"),
	}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		found = module.read_attachments(parts)
	assert {code: count for code, (count, _) in found.items()} == {"BOLT": 2, "NUT": 2}
	assert "WASHER" not in found


def test_a_picture_is_drawn_from_its_small_version_and_has_no_picture_to_draw_until_it_has_one():
	files = [
		attached(file_url="/files/bolt.png", file_name="bolt.png", thumbnail_url="/files/bolt_small.png"),
		attached(file_url="/private/files/photo.JPG", file_name="photo.JPG"),
		attached(file_url="/files/drawing.pdf", file_name="drawing.pdf"),
	]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		count, shown = module.read_attachments({"BOLT": item()})["BOLT"]
	assert count == 3
	assert shown == [
		{"url": "/files/bolt.png", "name": "bolt.png", "image": True, "src": "/files/bolt_small.png"},
		# no small version yet: the grid draws an icon, not the full picture
		{"url": "/private/files/photo.JPG", "name": "photo.JPG", "image": True, "src": ""},
		{"url": "/files/drawing.pdf", "name": "drawing.pdf", "image": False, "src": ""},
	]


def test_an_svg_is_drawn_as_it_is_because_it_has_no_small_version():
	files = [attached(file_url="/files/logo.svg", file_name="logo.svg")]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		_, shown = module.read_attachments({"BOLT": item()})["BOLT"]
	assert shown == [{"url": "/files/logo.svg", "name": "logo.svg", "image": True, "src": "/files/logo.svg"}]


def test_the_items_image_that_is_a_file_of_another_document_is_drawn_from_that_files_small_version():
	def get_all(doctype, filters, fields, **_):
		if "attached_to_doctype" in filters:
			return []
		assert filters["file_url"] == ["in", ["/files/main.png"]]
		return [{"file_url": "/files/main.png", "thumbnail_url": "/files/abc_small.jpg"}]

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.side_effect = get_all
		_, shown = module.read_attachments({"BOLT": item(image="/files/main.png")})["BOLT"]
	assert shown == [
		{"url": "/files/main.png", "name": "main.png", "image": True, "src": "/files/abc_small.jpg"}
	]


def test_all_the_files_of_one_item_are_listed_not_only_the_first_few():
	files = [attached(file_url=f"/files/{n}.pdf", file_name=f"{n}.pdf") for n in range(5)]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		frappe.db.get_value.return_value = None
		listed = module.read_item_files("BOLT")
	assert [file["name"] for file in listed] == [f"{n}.pdf" for n in range(5)]


def test_the_items_own_image_comes_first_and_only_a_few_files_are_shown_with_the_count_of_all():
	files = [attached(file_url=f"/files/{n}.pdf", file_name=f"{n}.pdf") for n in range(5)]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		count, shown = module.read_attachments({"BOLT": item(image="/files/main.png")})["BOLT"]
	assert count == 6
	assert [file["url"] for file in shown] == ["/files/main.png", "/files/0.pdf", "/files/1.pdf"]
	assert len(shown) == module.ATTACHMENT_PREVIEW


def test_a_page_of_items_is_read_with_the_users_permissions_sorted_and_cut():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = [
			{**dict.fromkeys(module.ITEM_FIELDS), "name": "BOLT", "item_name": "Bolt M8"}
		]
		found = module.list_items(
			frozenset({"B", "A"}), {"item_name": "bolt"}, False, "item_name", True, 40, 20
		)
	assert [part.name for part in found] == ["BOLT"]
	assert frappe.get_list.call_args.args == (module.ITEM,)
	assert frappe.get_list.call_args.kwargs == {
		"filters": {"disabled": 0, "item_group": ["in", ["A", "B"]], "item_name": ["like", "%bolt%"]},
		"fields": module.ITEM_FIELDS,
		"order_by": "`tabItem`.`item_name` desc, `tabItem`.`name` desc",
		"offset": 40,
		"limit": 20,
	}


def test_the_text_under_item_filters_the_code_and_the_text_under_item_name_filters_the_name():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = []
		module.list_items(None, {"item_code": "BO", "item_name": "hex"}, True, "item_code", False, 0, 20)
	kwargs = frappe.get_list.call_args.kwargs
	assert kwargs["filters"] == {"name": ["like", "%BO%"], "item_name": ["like", "%hex%"]}
	assert kwargs["order_by"] == "`tabItem`.`name` asc"


def test_every_item_is_listed_when_no_group_and_no_text_are_given_and_disabled_ones_when_asked():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = []
		module.list_items(None, {}, True, "item_code", False, 0, 20)
	assert frappe.get_list.call_args.kwargs["filters"] == {}


@pytest.mark.parametrize("column", ["item_code", "item_name", "item_group", "brand", "stock_uom"])
def test_every_sort_column_is_a_field_of_the_item(column):
	assert module.SORT_FIELDS[column] in module.ITEM_FIELDS


def test_the_total_counts_the_items_the_user_may_read_with_the_same_filters_as_the_page():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = [{"total": 12345}]
		assert module.count_items(None, {"item_name": "bolt"}, False) == 12345
	kwargs = frappe.get_list.call_args.kwargs
	assert kwargs["filters"] == {"disabled": 0, "item_name": ["like", "%bolt%"]}
	assert kwargs["order_by"] is None
