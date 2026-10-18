# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.site_defaults import site_defaults as module


def row(name1, hidden=0, is_standard=1):
	return SimpleNamespace(name1=name1, hidden=hidden, is_standard=is_standard)


@pytest.fixture
def site():
	"""A site with CRM installed and its three standard items; `ensure_document` is mocked out."""
	crm_settings = SimpleNamespace(
		dropdown_items=[row("settings"), row("about"), row("logout")], save=mock.Mock()
	)
	crm_settings.get = lambda key: getattr(crm_settings, key)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "ensure_document") as ensure_document,
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp", "crm"]
		frappe.get_single.return_value = crm_settings
		yield SimpleNamespace(frappe=frappe, ensure_document=ensure_document, crm=crm_settings)


def test_the_update_pop_up_is_turned_off_in_system_settings(site):
	module.apply_site_defaults()

	site.ensure_document.assert_called_once_with(
		"System Settings", "System Settings", {"disable_system_update_notification": 1}
	)


def test_with_crm_installed_only_the_about_item_is_hidden_and_saved(site):
	module.apply_site_defaults()

	assert [(item.name1, item.hidden) for item in site.crm.dropdown_items] == [
		("settings", 0),
		("about", 1),
		("logout", 0),
	]
	site.frappe.get_single.assert_called_once_with("FCRM Settings")
	site.crm.save.assert_called_once_with()


def test_a_second_run_saves_nothing(site):
	module.apply_site_defaults()
	module.apply_site_defaults()

	site.crm.save.assert_called_once_with()


def test_without_crm_its_settings_are_not_touched_and_the_system_setting_is_still_applied(site):
	site.frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]

	module.apply_site_defaults()

	site.frappe.get_single.assert_not_called()
	site.ensure_document.assert_called_once()


def test_a_missing_about_row_is_no_error_and_saves_nothing(site):
	site.crm.dropdown_items = [row("settings"), row("logout")]

	module.apply_site_defaults()

	site.crm.save.assert_not_called()


def test_a_custom_row_named_about_is_not_the_standard_item(site):
	site.crm.dropdown_items = [row("about", is_standard=0)]

	module.apply_site_defaults()

	assert site.crm.dropdown_items[0].hidden == 0
	site.crm.save.assert_not_called()
