# License: MIT

from unittest import mock

import pytest

from hub_erp.service import apply as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "apply_custom_fields") as custom_fields,
		mock.patch.object(module, "apply_defaults", return_value=["warranty_starts_on"]),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		yield mock.Mock(frappe=frappe, custom_fields=custom_fields)


def test_the_fields_and_the_default_are_made(site):
	assert module.apply_service() == ["warranty_starts_on"]
	site.custom_fields.assert_called_once_with()


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_service() == []
	site.custom_fields.assert_not_called()
