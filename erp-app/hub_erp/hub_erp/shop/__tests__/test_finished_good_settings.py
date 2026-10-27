# License: MIT

import importlib
import sys
import types
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import finished_good_settings as module
from hub_erp.shop.in_tree import InTree

FIELDS = {
	"disabled": "Check",
	"brand": "Link",
	"customer_code": "Data",
	"weight_per_unit": "Float",
	"item_group": "Link",
	"image": "Attach Image",
	"section": "Section Break",
}


# The DocType a Link field points at, and whether that DocType is a tree (has a parent, `lft` and `rgt`).
LINKS = {"brand": "Brand", "item_group": "Item Group"}
TREES = {"Item Group"}


def meta_of(doctype):
	meta = mock.MagicMock()
	meta.is_tree = doctype in TREES
	meta.get_field.side_effect = lambda name: (
		SimpleNamespace(fieldtype=FIELDS[name], options=LINKS.get(name)) if name in FIELDS else None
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


def _with_flag(row):
	"""A filter row as (field, values) or (field, values, include_children); the flag defaults to off."""
	return (*row, 0) if len(row) == 2 else row


def settings(enabled=1, title="Find parts", levels=("brand", "item_group"), conditions=()):
	return SimpleNamespace(
		enabled=enabled,
		title=title,
		levels=[SimpleNamespace(item_field=field) for field in levels],
		conditions=[
			SimpleNamespace(item_field=field, values=values, include_children=children)
			for field, values, children in map(_with_flag, conditions)
		],
	)


def setup_of(doc):
	with mock.patch.object(module.frappe, "get_cached_doc", return_value=doc) as found:
		result = module.settings_setup()
	found.assert_called_once_with("Shop Finished Good Filter Settings")
	return result


def test_value_lines_keep_order_and_drop_blanks_and_repeats():
	assert module.value_lines(" Spirit\n\nSole \nSpirit\n") == ["Spirit", "Sole"]
	assert module.value_lines(None) == []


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


def test_the_page_gives_the_shape_the_hook_gives():
	result = setup_of(
		settings(conditions=[("disabled", "0"), ("brand", "Spirit\nXterra"), ("item_group", "Treadmills")])
	)

	assert result.label == "Find parts"
	assert result.levels == ("brand", "item_group")
	# One value is equals (a Check field holds a number), several are any of.
	assert result.filters == {"disabled": 0, "brand": ["Spirit", "Xterra"], "item_group": "Treadmills"}


def test_a_float_field_value_is_a_number():
	result = setup_of(settings(conditions=[("weight_per_unit", "2.5")]))
	assert result.filters == {"weight_per_unit": 2.5}


def test_a_bad_number_for_a_number_field_is_refused():
	with pytest.raises(ValueError):
		module.typed("disabled", "yes")
	assert module.typed("brand", "yes") == "yes"


CONTROLLER = "hub_erp.hub_erp.doctype.shop_finished_good_filter_settings.shop_finished_good_filter_settings"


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
		):
			yield controller.ShopFinishedGoodFilterSettings
	sys.modules.pop(CONTROLLER, None)


def page(conditions):
	doc = settings(conditions=conditions)
	for idx, row in enumerate(doc.conditions, start=1):
		row.idx = idx
	return doc


def test_saving_refuses_a_filter_named_twice(controller):
	with pytest.raises(Refused, match="Row 2: brand is a filter twice"):
		controller.validate(page([("brand", "Spirit"), ("brand", "Xterra")]))


def test_saving_refuses_a_value_that_is_not_a_number_for_a_number_field(controller):
	with pytest.raises(Refused, match="Row 1: yes is not a number"):
		controller.validate(page([("disabled", "yes")]))


def test_saving_keeps_good_filters_one_value_on_each_line(controller):
	doc = page([("disabled", "0"), ("brand", " Spirit\n\nXterra\n")])
	controller.validate(doc)
	assert [row.values for row in doc.conditions] == ["0", "Spirit\nXterra"]


def test_a_filter_with_child_groups_ticked_is_a_group_and_every_group_under_it():
	result = setup_of(
		settings(conditions=[("item_group", "Finished Goods\nSpare Finished Goods", 1), ("disabled", "0")])
	)
	assert result.filters == {"item_group": InTree("Finished Goods", "Spare Finished Goods"), "disabled": 0}


def test_only_a_link_to_a_tree_has_child_groups():
	assert module.tree_doctype("item_group") == "Item Group"
	assert module.tree_doctype("brand") is None
	assert module.tree_doctype("customer_code") is None
	assert module.tree_doctype("no_such_field") is None


def test_saving_refuses_child_groups_on_a_field_that_is_not_a_tree(controller):
	with pytest.raises(Refused, match="Row 1: brand is not a link to a tree"):
		controller.validate(page([("brand", "Spirit", 1)]))


def test_saving_takes_child_groups_on_a_tree_field(controller):
	doc = page([("item_group", "Finished Goods", 1)])
	controller.validate(doc)
	assert doc.conditions[0].values == "Finished Goods"
