# License: MIT
"""The seam of the check when Website Settings is saved (`brand_fields.validate_theme`, its `validate` hook). The
accents near the problem color are the theme report's ("Status colors")."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.branding import brand_fields


class Refused(Exception):
	pass


@pytest.fixture
def frappe():
	with mock.patch.object(brand_fields, "frappe") as frappe:
		frappe.throw.side_effect = Refused
		yield frappe


def settings(accent, gray):
	values = {"hub_accent": accent, "hub_gray": gray}
	return SimpleNamespace(get=values.get)


@pytest.mark.parametrize(("accent", "gray"), [("iris", None), (None, "slate")])
def test_one_scale_without_the_other_is_refused(frappe, accent, gray):
	with pytest.raises(Refused):
		brand_fields.validate_theme(settings(accent, gray))


def test_an_accent_close_to_red_and_tomato_is_saved_with_a_warning_that_names_it(frappe):
	brand_fields.validate_theme(settings("ruby", "mauve"))

	assert "ruby" in frappe.msgprint.call_args.args[0]


@pytest.mark.parametrize(("accent", "gray"), [("iris", "slate"), ("crimson", "mauve"), (None, None)])
def test_a_clear_pair_or_no_theme_is_saved_with_no_word(frappe, accent, gray):
	brand_fields.validate_theme(settings(accent, gray))

	assert frappe.msgprint.call_count + frappe.throw.call_count == 0
