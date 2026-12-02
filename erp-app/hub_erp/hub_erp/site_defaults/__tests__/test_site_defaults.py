# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.site_defaults import site_defaults as module


def row(name1, hidden=0, is_standard=1):
	return SimpleNamespace(name1=name1, hidden=hidden, is_standard=is_standard)


class Singles:
	"""`tabSingles` for System Settings, as `frappe.db` reads and writes it one field at a time."""

	def __init__(self, **values):
		self.values = {"System Settings": dict(values), "Print Settings": {"pdf_generator": "wkhtmltopdf"}}
		self.defaults = {}
		self.writes = 0

	def get_default(self, key):
		return self.defaults.get(key)

	def set_default(self, key, value):
		self.defaults[key] = value

	def get_single_value(self, doctype, field):
		return self.values[doctype].get(field)

	def set_single_value(self, doctype, field, value):
		self.values[doctype][field] = value
		self.writes += 1


@pytest.fixture
def site():
	"""A site with CRM installed and its three standard items. System Settings has the update pop-up on."""
	crm_settings = SimpleNamespace(
		dropdown_items=[row("settings"), row("about"), row("logout")], save=mock.Mock()
	)
	crm_settings.get = lambda key: getattr(crm_settings, key)
	singles = Singles(disable_system_update_notification=0, language="en", time_zone="Asia/Taipei")
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db = singles
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp", "crm"]
		frappe.get_single.return_value = crm_settings
		yield SimpleNamespace(frappe=frappe, singles=singles, crm=crm_settings)


def system_setting(site):
	return site.singles.values["System Settings"]["disable_system_update_notification"]


def test_the_update_pop_up_is_turned_off_in_system_settings(site):
	module.apply_site_defaults()

	assert system_setting(site) == 1


def test_a_new_site_before_the_setup_wizard_gets_the_setting(site):
	"""No language or time_zone yet: a save of the whole System Settings fails the framework's mandatory check."""
	site.singles.values["System Settings"] = {"disable_system_update_notification": None}
	site.frappe.get_doc.return_value.save.side_effect = Exception(
		"MandatoryError: [System Settings, System Settings]: language, time_zone"
	)

	module.apply_site_defaults()

	assert system_setting(site) == 1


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
	assert site.singles.writes == 2


def test_without_crm_its_settings_are_not_touched_and_the_system_setting_is_still_applied(site):
	site.frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]

	module.apply_site_defaults()

	site.frappe.get_single.assert_not_called()
	assert system_setting(site) == 1


def test_a_missing_about_row_is_no_error_and_saves_nothing(site):
	site.crm.dropdown_items = [row("settings"), row("logout")]

	module.apply_site_defaults()

	site.crm.save.assert_not_called()


def test_a_custom_row_named_about_is_not_the_standard_item(site):
	site.crm.dropdown_items = [row("about", is_standard=0)]

	module.apply_site_defaults()

	assert site.crm.dropdown_items[0].hidden == 0
	site.crm.save.assert_not_called()


def pdf_generator(site):
	return site.singles.values["Print Settings"]["pdf_generator"]


def test_the_pdf_generator_becomes_chrome(site):
	module.apply_site_defaults()

	assert pdf_generator(site) == "chrome"


def test_a_company_that_picked_another_pdf_generator_keeps_it(site):
	module.apply_site_defaults()
	site.singles.values["Print Settings"]["pdf_generator"] = "wkhtmltopdf"

	module.apply_site_defaults()

	assert pdf_generator(site) == "wkhtmltopdf"
