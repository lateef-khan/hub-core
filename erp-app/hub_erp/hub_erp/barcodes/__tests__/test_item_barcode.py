# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.barcodes import item_barcode as module


def item(**values):
	fields = {
		"name": "P-100",
		"item_code": "P-100",
		"is_stock_item": 1,
		"has_variants": 0,
		"barcodes": [],
	}
	fields.update(values)
	doc = SimpleNamespace(**fields)
	doc.append = lambda table, row: getattr(doc, table).append(row)
	return doc


@pytest.fixture
def site():
	"""A site with the setting on, and no other item holding a barcode."""
	with mock.patch.object(module, "frappe") as frappe:
		state = SimpleNamespace(setting=1, taken=set())
		frappe.db.get_single_value.side_effect = lambda doctype, field: (
			state.setting if (doctype, field) == ("Stock Settings", "barcode_from_item_code") else None
		)
		frappe.db.exists.side_effect = lambda doctype, filters: (
			doctype == "Item Barcode" and filters["barcode"] in state.taken
		)
		yield state


def test_a_stock_item_without_a_barcode_gets_its_item_code_as_its_barcode(site):
	doc = item()
	assert module.add_item_code_barcode(doc) is True
	assert doc.barcodes == [{"barcode": "P-100"}]


def test_nothing_is_added_while_the_setting_is_off(site):
	site.setting = 0
	doc = item()
	assert module.add_item_code_barcode(doc) is False
	assert doc.barcodes == []


def test_an_item_that_already_has_a_barcode_keeps_just_that_one(site):
	doc = item(barcodes=[{"barcode": "4006381333931"}])
	assert module.add_item_code_barcode(doc) is False
	assert doc.barcodes == [{"barcode": "4006381333931"}]


@pytest.mark.parametrize("values", [{"is_stock_item": 0}, {"has_variants": 1}])
def test_an_item_that_is_not_stocked_or_is_a_template_gets_no_barcode(site, values):
	doc = item(**values)
	assert module.add_item_code_barcode(doc) is False
	assert doc.barcodes == []


def test_an_item_code_that_is_another_items_barcode_is_left_out_so_the_save_goes_on(site):
	site.taken.add("P-100")
	doc = item()
	assert module.add_item_code_barcode(doc) is False
	assert doc.barcodes == []
