# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.parts_explorer import items as module
from hub_erp.parts_explorer.types.item_info import ItemInfo

TODAY = date(2026, 10, 20)


@pytest.fixture(autouse=True)
def translate():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


def item(**values):
	return ItemInfo(
		**{
			"name": "BOLT",
			"item_name": "Bolt M8",
			"item_group": "Fasteners",
			"stock_uom": "Nos",
			"brand": "",
			"disabled": False,
			"end_of_life": None,
			"has_variants": False,
			"variant_of": "",
			"image": "",
			**values,
		}
	)


@pytest.mark.parametrize(
	("values", "status"),
	[
		({}, "Enabled"),
		({"disabled": True, "end_of_life": date(2020, 1, 1)}, "Disabled"),
		({"end_of_life": date(2026, 10, 19), "has_variants": True}, "Expired"),
		({"end_of_life": TODAY}, "Enabled"),
		({"has_variants": True, "variant_of": "X"}, "Template"),
		({"variant_of": "X"}, "Variant"),
	],
)
def test_status_follows_the_item_lists_own_order_of_checks(values, status):
	assert module.item_status(item(**values), TODAY) == status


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


def test_attachments_are_the_files_plus_an_image_that_is_not_one_of_them():
	files = [
		{"attached_to_name": "BOLT", "file_url": "/files/bolt.png"},
		{"attached_to_name": "BOLT", "file_url": "/files/drawing.pdf"},
		{"attached_to_name": "NUT", "file_url": "/files/nut.pdf"},
	]
	parts = {
		"BOLT": item(
			name="BOLT", image="/files/bolt.png"
		),  # the image is an attached file: not counted twice
		"NUT": item(name="NUT", image="https://example.com/nut.png"),  # a link, not a file: counts
		"WASHER": item(name="WASHER"),
	}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.return_value = files
		counts = module.count_attachments(parts)
	assert counts == {"BOLT": 2, "NUT": 2}
