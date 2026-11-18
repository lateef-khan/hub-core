# License: MIT
"""The seam of the check when Website Settings is saved (`brand_fields.validate_brand_color`, its `validate` hook).
The ratios and the status colors are the theme report's ("Brand samples and contrast", "Watch-outs")."""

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


def settings(color):
	return SimpleNamespace(get=lambda field: color if field == "hub_brand_color" else None)


def test_a_color_white_text_cannot_be_read_on_is_refused(frappe):
	with pytest.raises(Refused):
		brand_fields.validate_brand_color(settings("#F5C400"))

	assert "1.64:1" in frappe.throw.call_args.args[0]


def test_a_color_close_to_a_status_color_is_saved_with_a_warning_that_names_it(frappe):
	brand_fields.validate_brand_color(settings("#2E7D32"))

	assert "green" in frappe.msgprint.call_args.args[0]


def test_a_blue_is_saved_with_no_word(frappe):
	brand_fields.validate_brand_color(settings("#015BB5"))

	assert frappe.msgprint.call_count + frappe.throw.call_count == 0
