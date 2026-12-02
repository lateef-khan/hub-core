# License: MIT
"""The expected numbers come from `phonenumbers` itself (the library's own answers for each way of typing a number,
read from the framework's bundled copy) and from the form the framework's own Phone field stores (`"<isd>-" + <number>`,
frappe/public/js/frappe/form/controls/phone.js), not from the code under test."""

from unittest import mock

import pytest

from hub_erp.shared import phone as module


@pytest.mark.parametrize(
	("typed", "stored"),
	[
		("(512) 555-0142", "+1-5125550142"),
		("512.555.0142", "+1-5125550142"),
		("5125550142", "+1-5125550142"),
		("1 512 555 0142", "+1-5125550142"),
		("+1 512 555 0142", "+1-5125550142"),
		# The framework's own Phone field already stores this form.
		("+1-5125550142", "+1-5125550142"),
		("800-FLOWERS", "+1-8003569377"),
		("011 44 20 7946 0958", "+44-2079460958"),
		("+44 20 7946 0958", "+44-2079460958"),
		# An extension follows a comma, the dial-pause sign the framework's own pattern allows.
		("512-555-0142 x204", "+1-5125550142,204"),
		# An Italian number keeps the zero that is part of it.
		("+39 06 1234 5678", "+39-0612345678"),
	],
)
def test_every_way_of_typing_a_number_gives_the_same_stored_form(typed, stored):
	assert module.normalize(typed, "US") == stored


@pytest.mark.parametrize(
	"typed",
	[
		"555-0142",  # local only: no area code
		"020 7946 0958",  # a UK number typed without its country code
		"(512) 555-01",  # too short
		"+1 (999) 555-0142",  # 999 is not an area code
		"ext",
		"",
		None,
	],
)
def test_text_that_is_not_a_valid_number_is_not_changed_into_one(typed):
	assert module.normalize(typed, "US") is None


def test_a_number_with_its_country_code_needs_no_home_country():
	assert module.normalize("+44 20 7946 0958", None) == "+44-2079460958"


def test_a_number_without_a_country_code_and_no_home_country_is_not_a_number():
	assert module.normalize("(512) 555-0142", None) is None


def test_the_home_country_is_the_code_of_the_country_in_system_settings():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_system_settings.return_value = "United States"
		frappe.get_cached_value.return_value = "us"

		assert module.home_region() == "US"

		frappe.get_system_settings.assert_called_once_with("country")
		frappe.get_cached_value.assert_called_once_with("Country", "United States", "code")


@pytest.mark.parametrize(("country", "code"), [(None, None), ("", None), ("Atlantis", None)])
def test_a_site_with_no_known_country_has_no_home_country(country, code):
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_system_settings.return_value = country
		frappe.get_cached_value.return_value = code

		assert module.home_region() is None
