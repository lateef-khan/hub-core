# License: MIT

from unittest import mock

import pytest

from hub_erp.service import settings as module


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe


def test_the_warranty_starts_on_the_delivery_date_until_a_user_says_otherwise(frappe):
	frappe.db.get_single_value.return_value = None
	assert module.warranty_starts_on() == "Delivery date"
	frappe.db.get_single_value.return_value = "Invoice date"
	assert module.warranty_starts_on() == "Invoice date"


def test_the_default_goes_in_where_nobody_has_saved_the_setting(frappe):
	frappe.db.get_value.return_value = None
	assert module.apply_defaults() == ["warranty_starts_on"]
	frappe.db.set_single_value.assert_called_once_with(
		"Support Settings", "warranty_starts_on", "Delivery date"
	)


def test_a_saved_setting_is_never_overwritten(frappe):
	frappe.db.get_value.return_value = "warranty_starts_on"
	assert module.apply_defaults() == []
	frappe.db.set_single_value.assert_not_called()
