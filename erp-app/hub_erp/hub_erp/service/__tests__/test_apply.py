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
		mock.patch.object(module, "apply_dealers", return_value=["dealer_group"]) as dealers,
		mock.patch.object(module, "apply_contractors", return_value=["contractor_group"]) as contractors,
		mock.patch.object(module, "apply_override_rights", return_value=["Maintenance Manager"]),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		yield mock.Mock(frappe=frappe, custom_fields=custom_fields, dealers=dealers, contractors=contractors)


def test_the_fields_and_the_defaults_are_made(site):
	assert module.apply_service() == [
		"warranty_starts_on",
		"dealer_group",
		"contractor_group",
		"Coverage Override rights of Maintenance Manager",
	]
	site.custom_fields.assert_called_once_with()


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_service() == []
	site.custom_fields.assert_not_called()
	site.dealers.assert_not_called()
	site.contractors.assert_not_called()
