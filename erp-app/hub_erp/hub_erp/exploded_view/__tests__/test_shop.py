# License: MIT

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.exploded_view import shop

SETUP = SimpleNamespace(label="Find parts for your finished good", levels=("brand", "item_group"), filters={})


def view_row(name, item, png=True, svg=True, turn="", import_turn=0):
	return {
		"name": name,
		"title": name,
		"item": item,
		"bom": None,
		"drawing_png": f"/private/files/{name}.png" if png else None,
		"drawing_svg": f"/private/files/{name}.svg" if svg else None,
		"turn": turn,
		"import_turn": import_turn,
	}


@pytest.fixture
def site():
	"""A shop whose finished good filter lists GT85 and F63 and whose setting names `dyaco_no`. `site.views` are the Exploded
	Views with "Show in shop" (the `get_all` answer); `site.published` the codes with a published Website Item."""
	with (
		mock.patch.object(shop, "frappe") as frappe,
		mock.patch.object(shop.finished_good_filter, "finished_good_setup", return_value=SETUP),
		mock.patch.object(shop.finished_good_filter, "finished_goods_in_scope") as in_scope,
		mock.patch.object(shop.settings, "callout_field", return_value="dyaco_no"),
	):
		frappe.DoesNotExistError = LookupError
		frappe.parse_json.side_effect = lambda value: value if isinstance(value, list) else json.loads(value)
		frappe.local.response = {}
		site = SimpleNamespace(frappe=frappe, in_scope=in_scope)
		finished_goods = {"GT85": "GT85 Treadmill", "F63": "F63 Treadmill"}
		in_scope.side_effect = lambda setup, codes: {
			code: finished_goods[code] for code in codes if code in finished_goods
		}
		site.views = [
			view_row("GT85-A", "GT85"),
			view_row("GT85-B", "GT85"),
			view_row("F63-A", "F63", svg=False),
			# Not imported yet: no motion picture, so not in the shop.
			view_row("F63-0", "F63", png=False),
		]
		site.published = {"BOLT": "bolt-gt85", "NUT": "nut"}

		def get_all(doctype, filters=None, **kwargs):
			if doctype == shop.EXPLODED_VIEW:
				items = filters["item"][1]
				assert filters["drawing_png"] == ["is", "set"]
				return [row for row in site.views if row["item"] in items and row["drawing_png"]]
			if doctype == shop.WEBSITE_ITEM:
				codes = filters["item_code"][1]
				return [
					{"item_code": code, "route": route}
					for code, route in site.published.items()
					if code in codes
				]
			return site.files

		site.files = ["file-1"]
		frappe.get_all.side_effect = get_all
		yield site


def test_a_page_address_names_the_finished_good_then_the_drawing_and_the_callout():
	assert shop.page_url("GT85") == "/parts-diagram/GT85"
	assert shop.page_url("GT 85/2", "GT85-YT101", "37") == "/parts-diagram/GT%2085%2F2?drawing=GT85-YT101#37"


def test_all_parts_for_this_finished_good_is_the_list_with_the_finished_good_ticked():
	assert (
		shop.parts_url("GT85") == "/all-products?field_filters=%7B%22finished_good%22%3A%5B%22GT85%22%5D%7D"
	)


def test_the_shop_asks_only_for_ticked_drawings_of_finished_goods_the_filter_lists(site):
	scope, views = shop.shown_views(SETUP, ["GT85", "TEST-RIG"])
	assert scope == {"GT85": "GT85 Treadmill"}
	assert [row["name"] for row in views] == ["GT85-A", "GT85-B"]
	filters = site.frappe.get_all.call_args.kwargs["filters"]
	assert filters == {"item": ["in", ["GT85"]], "show_in_shop": 1, "drawing_png": ["is", "set"]}


def test_a_finished_good_the_filter_leaves_out_has_no_drawing_even_when_ticked(site):
	assert shop.shown_views(SETUP, ["TEST-RIG"]) == ({}, [])
	site.frappe.get_all.assert_not_called()


def test_with_no_finished_good_filter_or_no_callout_field_the_shop_shows_no_drawing(site):
	assert shop.shown_views(None, ["GT85"]) == ({}, [])
	with mock.patch.object(shop.settings, "callout_field", return_value=""):
		assert shop.shown_views(SETUP, ["GT85"]) == ({}, [])
	site.in_scope.assert_not_called()


def joined(name):
	return {
		"name": name,
		"title": name,
		"item": "GT85",
		"drawing": f"/private/files/{name}.pdf",
		"page_width": 842,
		"page_height": 595,
		"turn": 0,
		"bom": "BOM-GT85-001",
		"callout_field": "dyaco_no",
		"hotspots": [
			{
				"name": "hs-1",
				"callout_number": "7",
				"x": 1,
				"y": 2,
				"w": 3,
				"h": 4,
				"anchors": [[5, 6]],
				"lines": [
					{
						"name": "l1",
						"item_code": "BOLT",
						"item_name": "Bolt",
						"qty": 2,
						"uom": "Nos",
						"bom_no": None,
					},
					{
						"name": "l2",
						"item_code": "SHIM",
						"item_name": "Shim",
						"qty": 1,
						"uom": "Nos",
						"bom_no": None,
					},
				],
			},
			{
				"name": "hs-2",
				"callout_number": "99",
				"x": 1,
				"y": 2,
				"w": 3,
				"h": 4,
				"anchors": None,
				"lines": [],
			},
		],
		"callouts": {"7": []},
	}


@pytest.fixture
def join():
	with mock.patch.object(shop.view, "join_view", side_effect=lambda doc, check: joined(doc.name)) as join:
		yield join


def test_the_page_shows_the_first_drawing_by_title_or_the_one_asked_for(site, join):
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(name=name)
	assert shop.shop_view("GT85")["name"] == "GT85-A"
	assert shop.shop_view("GT85", "GT85-B")["name"] == "GT85-B"
	assert shop.shop_view("GT85", "F63-A")["name"] == "GT85-A"
	assert join.call_args.kwargs == {"check": False}


def test_a_guest_gets_the_drawings_pictures_through_the_shop_call_never_by_their_private_address(site, join):
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(name=name)
	found = shop.shop_view("GT85")
	assert found["drawing_png"] == "/api/method/hub_erp.exploded_view.shop.drawing_file?view=GT85-A&kind=png"
	assert found["drawing_svg"] == "/api/method/hub_erp.exploded_view.shop.drawing_file?view=GT85-A&kind=svg"
	assert "private" not in repr(found) and found["bom"] == ""
	assert found["finished_good_name"] == "GT85 Treadmill"
	assert found["drawings"] == [{"view": "GT85-A", "title": "GT85-A"}, {"view": "GT85-B", "title": "GT85-B"}]


def test_the_guest_payload_names_no_pdf(site, join):
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(name=name)
	found = shop.shop_view("GT85")
	assert found["drawing"] == ""
	assert "pdf" not in json.dumps(found).lower()
	assert shop.shop_view("F63")["drawing_svg"] == ""


def test_a_turned_drawing_keeps_its_turn_in_the_guest_payload(site):
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(name=name)
	with mock.patch.object(
		shop.view, "join_view", side_effect=lambda doc, check: {**joined(doc.name), "turn": 90}
	):
		assert shop.shop_view("GT85")["turn"] == 90


def test_the_page_has_only_callouts_that_name_a_part_each_line_with_its_shop_page(site, join):
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(name=name)
	[spot] = shop.shop_view("GT85")["hotspots"]
	assert spot == {
		"callout_number": "7",
		"x": 1,
		"y": 2,
		"w": 3,
		"h": 4,
		"anchors": [[5, 6]],
		"lines": [
			{"item_code": "BOLT", "item_name": "Bolt", "qty": 2, "uom": "Nos", "route": "/bolt-gt85"},
			{"item_code": "SHIM", "item_name": "Shim", "qty": 1, "uom": "Nos", "route": ""},
		],
	}


def test_a_finished_good_with_no_drawing_in_the_shop_has_no_page(site):
	assert shop.shop_view("TEST-RIG") is None
	site.views = []
	assert shop.shop_view("GT85") is None


def test_the_svg_is_the_file_attached_to_the_shown_drawing_sent_as_a_file_not_a_page(site):
	site.frappe.db.get_value.return_value = "GT85"
	site.frappe.get_doc.return_value = SimpleNamespace(
		file_name="GT85-A.svg", get_content=lambda encodings: b"<svg/>" if encodings == () else ""
	)
	shop.drawing_file("GT85-A", "svg")
	assert site.frappe.local.response == {
		"filename": "GT85-A.svg",
		"filecontent": b"<svg/>",
		"type": "download",
		"content_type": "image/svg+xml",
	}
	filters = site.frappe.get_all.call_args.kwargs["filters"]
	assert filters == {
		"file_url": "/private/files/GT85-A.svg",
		"attached_to_doctype": "Exploded View",
		"attached_to_name": "GT85-A",
	}


def test_the_picture_is_sent_as_an_image_to_show(site):
	site.frappe.db.get_value.return_value = "GT85"
	site.frappe.get_doc.return_value = SimpleNamespace(
		file_name="GT85-A.png", get_content=lambda encodings: b"png"
	)
	shop.drawing_file("GT85-A", "png")
	assert site.frappe.local.response["content_type"] == "image/png"
	assert site.frappe.local.response["display_content_as"] == "inline"


def test_a_drawing_the_shop_does_not_show_has_no_file(site):
	site.frappe.db.get_value.return_value = "GT85"
	with pytest.raises(LookupError):
		shop.drawing_file("GT85-HIDDEN")
	with pytest.raises(LookupError):
		shop.drawing_file("F63-A", "svg")
	with pytest.raises(LookupError):
		shop.drawing_file("F63-0", "png")
	site.files = []
	with pytest.raises(LookupError):
		shop.drawing_file("GT85-A")


def test_the_source_pdf_is_never_sent(site):
	site.frappe.db.get_value.return_value = "GT85"
	with pytest.raises(LookupError):
		shop.drawing_file("GT85-A", "pdf")
	site.frappe.get_doc.assert_not_called()


def test_the_cards_are_one_for_each_picked_finished_good_with_a_drawing_in_the_order_picked(site):
	cards = shop.shop_drawings('["F63", "TEST-RIG", "GT85", "F63"]')
	assert cards == [
		{
			"finished_good": "F63",
			"finished_good_name": "F63 Treadmill",
			"title": "F63-A",
			"image": "/api/method/hub_erp.exploded_view.shop.drawing_file?view=F63-A&kind=png",
			"turn": 0,
			"url": "/parts-diagram/F63",
		},
		{
			"finished_good": "GT85",
			"finished_good_name": "GT85 Treadmill",
			"title": "GT85-A",
			"image": "/api/method/hub_erp.exploded_view.shop.drawing_file?view=GT85-A&kind=png",
			"turn": 0,
			"url": "/parts-diagram/GT85",
		},
	]


def test_a_card_turns_its_picture_as_the_drawing_page_does(site):
	site.views = [
		view_row("GT85-A", "GT85", import_turn=90),
		view_row("F63-A", "F63", turn="180", import_turn=90),
	]
	cards = shop.shop_drawings('["GT85", "F63"]')
	assert [card["turn"] for card in cards] == [90, 180]


def test_a_part_links_to_the_drawings_of_its_finished_goods_at_its_first_callout(site):
	site.frappe.db.exists.return_value = True
	found = [
		{"view": "GT85-B", "title": "GT85-B", "item": "GT85", "callouts": ["37", "41"]},
		{"view": "GT85-C", "title": "GT85-C", "item": "GT85", "callouts": ["2"]},
	]
	with (
		mock.patch.object(shop.finished_good_filter, "parents_of_part", return_value=["GT85"]),
		mock.patch.object(shop.parts, "drawings_showing", return_value=found) as showing,
	):
		links = shop.shop_drawings_for_part("BOLT")
	assert links == {
		"GT85": {"title": "GT85-B", "callouts": ["37", "41"], "url": "/parts-diagram/GT85?drawing=GT85-B#37"}
	}
	item_code, views, field = showing.call_args.args
	assert (item_code, [row["name"] for row in views], field) == ("BOLT", ["GT85-A", "GT85-B"], "dyaco_no")


def test_a_part_that_is_not_published_links_to_no_drawing(site):
	site.frappe.db.exists.return_value = False
	assert shop.shop_drawings_for_part("BOLT") == {}


def product_info(price=None, **values):
	return {
		"product_info": {"price": price or {}, "qty": 0, "uom": "Nos", "sales_uom": None, **values},
		"cart_settings": {
			"enabled": 1,
			"show_price": 1,
			"show_stock_availability": 1,
			"hide_price_for_guest": 0,
		},
	}


def test_the_offers_are_webshops_own_for_the_published_parts_only(site):
	site.frappe.session.user = "Guest"
	answers = {
		"BOLT": product_info({"formatted_price": "$ 1.00", "formatted_price_sales_uom": "$ 1.00"}, in_stock=1)
	}
	with mock.patch.object(
		shop, "get_product_info_for_website", side_effect=lambda code, **kw: answers[code]
	) as info:
		answer = shop.part_offers('["SHIM", "BOLT"]')
	info.assert_called_once_with("BOLT", skip_quotation_creation=True)
	assert answer["guest"] is True
	assert (
		answer["settings"]["show_price"] is True and answer["settings"]["allow_items_not_in_stock"] is False
	)
	assert answer["parts"] == {
		"BOLT": {
			"price": "$ 1.00",
			"mrp": None,
			"uom": "Nos",
			"in_stock": 1,
			"on_backorder": False,
			"stock_qty": None,
			"show_stock_qty": False,
			"in_cart": 0,
		}
	}


def test_a_signed_in_customer_gets_the_quantity_in_their_cart(site):
	site.frappe.session.user = "jane@example.com"
	with mock.patch.object(shop, "get_product_info_for_website", return_value=product_info(qty=3)) as info:
		answer = shop.part_offers(["BOLT"])
	info.assert_called_once_with("BOLT")
	assert answer["parts"]["BOLT"]["in_cart"] == 3


def test_a_user_webshops_cart_refuses_still_gets_price_and_stock(site):
	site.frappe.session.user = "admin@example.com"

	def info(code, skip_quotation_creation=False):
		if not skip_quotation_creation:
			raise ValueError("no customer")
		return product_info({"formatted_price": "$ 2.00"})

	with mock.patch.object(shop, "get_product_info_for_website", side_effect=info):
		assert shop.part_offers(["BOLT"])["parts"]["BOLT"]["price"] == "$ 2.00"
