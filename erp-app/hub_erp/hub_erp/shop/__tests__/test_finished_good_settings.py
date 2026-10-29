# License: MIT

import importlib
import json
import sys
import types
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import finished_good_settings as module

FIELDS = {
	"disabled": "Check",
	"brand": "Link",
	"customer_code": "Data",
	"weight_per_unit": "Float",
	"item_group": "Link",
	"image": "Attach Image",
	"section": "Section Break",
}


def meta_of(_doctype):
	meta = mock.MagicMock()
	meta.get_field.side_effect = lambda name: (
		SimpleNamespace(fieldtype=FIELDS[name]) if name in FIELDS else None
	)
	return meta


@pytest.fixture(autouse=True)
def item_meta():
	with (
		mock.patch.object(module.frappe, "get_meta", side_effect=meta_of),
		mock.patch.object(module.frappe.model, "default_fields", ("name", "creation")),
		mock.patch.object(module.frappe.model, "data_fieldtypes", ("Check", "Link", "Float", "Attach Image")),
	):
		yield


def settings(enabled=1, title="Find parts", levels=("brand", "item_group"), filters=""):
	return SimpleNamespace(
		enabled=enabled,
		title=title,
		levels=[SimpleNamespace(item_field=field) for field in levels],
		filters=filters,
	)


def setup_of(doc):
	with (
		mock.patch.object(module.frappe, "get_cached_doc", return_value=doc) as found,
		mock.patch.object(module.frappe, "parse_json", side_effect=json.loads),
	):
		result = module.settings_setup()
	found.assert_called_once_with("Shop Finished Good Filter Settings")
	return result


@pytest.mark.parametrize(
	("fieldname", "expected"),
	[
		("brand", True),
		("name", True),
		("section", False),
		("no_such_field", False),
	],
)
def test_which_names_are_item_fields(fieldname, expected):
	assert module.is_item_field(fieldname) is expected


def test_a_page_that_is_off_gives_no_setup():
	assert setup_of(settings(enabled=0)) is None


def test_a_page_with_no_level_gives_no_setup():
	assert setup_of(settings(levels=())) is None


def test_the_page_gives_its_title_levels_and_filters_in_frappes_format():
	saved = '[["Item", "disabled", "=", 0], ["Item", "item_group", "descendants of (inclusive)", "Finished Goods"]]'
	result = setup_of(settings(filters=saved))

	assert result.label == "Find parts"
	assert result.levels == ("brand", "item_group")
	assert result.filters == [
		["Item", "disabled", "=", 0],
		["Item", "item_group", "descendants of (inclusive)", "Finished Goods"],
	]


def test_a_page_with_no_filters_gives_an_empty_list():
	assert setup_of(settings(filters=None)).filters == []


CONTROLLER = "hub_erp.hub_erp.doctype.shop_finished_good_filter_settings.shop_finished_good_filter_settings"


# What the catalog filter check answers for a text: the filters as the text to save, or empty text for none.
CHECKED = {"": "", '[ ["Item","disabled","=",0] ]': '[["Item", "disabled", "=", 0]]'}


class Refused(Exception):
	pass


def refuse(message):
	raise Refused(message)


@pytest.fixture
def controller():
	"""The settings controller, on a plain `Document` so `validate` runs with no site."""
	document = types.ModuleType("frappe.model.document")
	document.Document = type("Document", (), {})
	with mock.patch.dict(sys.modules, {"frappe.model.document": document}):
		sys.modules.pop(CONTROLLER, None)
		controller = importlib.import_module(CONTROLLER)
		with (
			mock.patch.object(controller, "_", side_effect=lambda text: text),
			mock.patch.object(controller.frappe, "throw", side_effect=refuse),
			mock.patch.object(controller.frappe, "msgprint") as msgprint,
			mock.patch.object(controller.catalog_filters, "check", side_effect=lambda raw: CHECKED[raw]),
		):
			yield SimpleNamespace(
				validate=controller.ShopFinishedGoodFilterSettings.validate, msgprint=msgprint
			)
	sys.modules.pop(CONTROLLER, None)


def page(levels=("brand",), filters=""):
	doc = settings(levels=levels, filters=filters)
	for idx, row in enumerate(doc.levels, start=1):
		row.idx = idx
	return doc


def test_saving_refuses_an_item_field_that_does_not_exist(controller):
	with pytest.raises(Refused, match="Row 1: Item has no field no_such_field"):
		controller.validate(page(levels=("no_such_field",)))


def test_saving_refuses_a_level_named_twice(controller):
	with pytest.raises(Refused, match="Row 2: brand is a level twice"):
		controller.validate(page(levels=("brand", "brand")))


def test_saving_refuses_a_page_with_no_level(controller):
	with pytest.raises(Refused, match="Add at least one level"):
		controller.validate(page(levels=()))


def test_saving_keeps_the_filters_the_catalog_filter_check_gives_back(controller):
	doc = page(filters='[ ["Item","disabled","=",0] ]')
	controller.validate(doc)
	assert doc.filters == '[["Item", "disabled", "=", 0]]'
	controller.msgprint.assert_not_called()


def test_saving_with_no_filters_says_every_item_with_a_bom_is_a_finished_good(controller):
	controller.validate(page())
	controller.msgprint.assert_called_once()


def test_a_page_that_is_off_is_not_checked(controller):
	doc = page()
	doc.enabled = 0
	doc.levels = []
	controller.validate(doc)
	controller.msgprint.assert_not_called()
