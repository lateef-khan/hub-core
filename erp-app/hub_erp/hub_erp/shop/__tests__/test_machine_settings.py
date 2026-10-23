# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import machine_settings as module

FIELDS = {
	"disabled": "Check",
	"brand": "Link",
	"weight_per_unit": "Float",
	"item_group": "Link",
	"image": "Attach Image",
	"section": "Section Break",
}


@pytest.fixture(autouse=True)
def item_meta():
	meta = mock.MagicMock()
	meta.get_field.side_effect = lambda name: (
		SimpleNamespace(fieldtype=FIELDS[name]) if name in FIELDS else None
	)
	with (
		mock.patch.object(module.frappe, "get_meta", return_value=meta),
		mock.patch.object(module.frappe.model, "default_fields", ("name", "creation")),
		mock.patch.object(module.frappe.model, "data_fieldtypes", ("Check", "Link", "Float", "Attach Image")),
	):
		yield


def settings(enabled=1, title="Find parts", levels=("brand", "item_group"), conditions=()):
	return SimpleNamespace(
		enabled=enabled,
		title=title,
		levels=[SimpleNamespace(item_field=field) for field in levels],
		conditions=[SimpleNamespace(item_field=field, values=values) for field, values in conditions],
	)


def setup_of(doc):
	with mock.patch.object(module.frappe, "get_cached_doc", return_value=doc) as found:
		result = module.settings_setup()
	found.assert_called_once_with("Shop Machine Filter Settings")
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


def test_a_float_field_value_is_a_number_and_a_bad_number_stays_text():
	result = setup_of(settings(conditions=[("weight_per_unit", "2.5")]))
	assert result.filters == {"weight_per_unit": 2.5}
	result = setup_of(settings(conditions=[("weight_per_unit", "heavy")]))
	assert result.filters == {"weight_per_unit": "heavy"}
