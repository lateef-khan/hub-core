# License: MIT

from unittest import mock

import pytest

from hub_erp.item_explorer import items as module
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite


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
		found = module.read_alternatives(["BOLT", "BOLT-SS"])
	assert found == {"BOLT": ["BOLT-SS", "BOLT-ZN"], "BOLT-SS": ["BOLT"]}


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
			frozenset({"B", "A"}),
			{},
			[["Item", "disabled", "=", 0]],
			"item_name",
			True,
			40,
			20,
		)
	assert [part.name for part in found] == ["BOLT"]
	assert frappe.get_list.call_args.args == (module.ITEM,)
	assert frappe.get_list.call_args.kwargs == {
		"filters": [
			["Item", "item_group", "in", ["A", "B"]],
			["Item", "disabled", "=", 0],
		],
		"fields": module.ITEM_FIELDS,
		"order_by": "`tabItem`.`item_name` desc, `tabItem`.`name` desc",
		"offset": 40,
		"limit": 20,
		"distinct": True,
	}


ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


@pytest.fixture
def site():
	site = FakeSite()
	site.add("Item", "BELT-T85", item_name="Drive belt", disabled=0)
	site.add("Item", "T85", item_name="T85 Treadmill", disabled=0)
	site.add("Item", "HEX-50%", item_name="Hex bolt, 50% off", disabled=0)
	site.add("Item", "HEX-500", item_name="Hex bolt 500", disabled=0)
	site.item_search_index(ITEM_INDEX)
	with site.serving(engine, module):
		yield site


def listed(texts):
	"""The codes of the Items listed, in code order: the fake site does not sort by a quoted column."""
	return sorted(part.name for part in module.list_items(None, texts, [], "item_code", False, 0, 20))


def test_the_text_under_item_finds_the_code_anywhere_and_the_text_under_item_name_the_name(site):
	assert listed({"item_code": "t85"}) == ["BELT-T85", "T85"]
	assert listed({"item_name": "readm"}) == ["T85"]
	assert listed({"item_code": "belt", "item_name": "drive"}) == ["BELT-T85"]


def test_the_text_under_item_finds_a_template_and_a_disabled_item_by_the_start_of_their_code_only(site):
	site.add("Item", "T85-FRAME", item_name="T85 frame", has_variants=1, disabled=0)
	site.add("Item", "T85-OLD", item_name="Old T85", disabled=1)
	site.add("Item", "BASE-T85", item_name="T85 base", has_variants=1, disabled=0)

	assert listed({"item_code": "t85"}) == ["BELT-T85", "T85", "T85-FRAME", "T85-OLD"]
	assert listed({"item_name": "t85"}) == ["T85"]


def test_a_percent_sign_under_a_heading_is_matched_as_typed(site):
	assert listed({"item_code": "HEX-50%"}) == ["HEX-50%"]


def test_a_text_shorter_than_three_characters_filters_nothing_yet(site):
	assert listed({"item_code": "T8"}) == ["BELT-T85", "HEX-50%", "HEX-500", "T85"]


def test_a_text_finds_the_items_in_the_table_when_the_item_index_cannot_answer(site):
	site.item_search_index(ITEM_INDEX, built=False)

	assert listed({"item_code": "t85"}) == ["BELT-T85", "T85"]
	assert listed({"item_name": "readm"}) == ["T85"]
	assert listed({"item_code": "belt", "item_name": "drive"}) == ["BELT-T85"]


def test_every_item_is_listed_when_no_group_no_text_and_no_item_filter_are_given():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = []
		module.list_items(None, {}, [], "item_code", False, 0, 20)
	assert frappe.get_list.call_args.kwargs["filters"] == []


def test_a_filter_on_a_table_of_item_goes_to_the_list_query_which_lists_each_item_once():
	in_table = [["Item Barcode", "barcode", "like", "%12%"]]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.return_value = []
		module.list_items(None, {}, [["Item", "brand", "=", "X"], *in_table], "item_code", False, 0, 20)
	kwargs = frappe.get_list.call_args.kwargs
	assert kwargs["filters"] == [["Item", "brand", "=", "X"], *in_table]
	assert kwargs["distinct"] is True


def test_the_items_that_pass_the_item_filters_are_the_ones_the_database_returns():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = ["B"]
		found = module.read_matching(["A", "B"], [["Item", "disabled", "=", 0]])
	assert found == {"B"}
	assert frappe.get_all.call_args.kwargs["filters"] == [
		["Item", "disabled", "=", 0],
		["Item", "name", "in", ["A", "B"]],
	]


def test_every_item_passes_when_there_is_no_item_filter():
	with mock.patch.object(module, "frappe") as frappe:
		assert module.read_matching(["A", "B"], []) == {"A", "B"}
	frappe.get_all.assert_not_called()


@pytest.mark.parametrize("column", ["item_code", "item_name", "item_group", "brand", "stock_uom"])
def test_every_sort_column_is_a_field_of_the_item(column):
	assert module.SORT_FIELDS[column] in module.ITEM_FIELDS


def test_the_total_counts_the_items_the_user_may_read_with_the_same_filters_as_the_page():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.qb.from_.return_value.select.return_value.run.return_value = [(12345,)]
		assert module.count_items(None, {}, [["Item", "disabled", "=", 0]]) == 12345
	kwargs = frappe.get_list.call_args.kwargs
	assert kwargs["filters"] == [["Item", "disabled", "=", 0]]
	assert (kwargs["distinct"], kwargs["order_by"], kwargs["run"]) == (True, None, 0)
	frappe.qb.from_.assert_called_once_with(frappe.get_list.return_value)
