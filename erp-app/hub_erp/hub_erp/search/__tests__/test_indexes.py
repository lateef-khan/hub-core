# License: MIT

from unittest import mock

import pytest

from hub_erp.search import indexes as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_property_setter") as make_property_setter,
		mock.patch.object(module, "build_index_in_background") as build,
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		frappe.db.exists.return_value = False
		frappe.get_meta.return_value.get_field.return_value.search_index = 0
		# A site whose Global Defaults was saved with the Item Search Index off.
		frappe.db.get_singles_dict.return_value = {"default_company": "Acme", "enable_item_search_index": 0}
		yield mock.Mock(frappe=frappe, make_property_setter=make_property_setter, build=build)


def test_each_searched_field_is_indexed_through_a_property_setter_and_its_column_brought_up_to_it(site):
	assert module.apply_search_indexes() == [
		"Serial No customer index",
		"Contact Phone phone index",
		"Task serial_no index",
		"Task customer index",
	]

	assert site.make_property_setter.call_args_list == [
		mock.call("Serial No", "customer", "search_index", 1, "Check"),
		mock.call("Contact Phone", "phone", "search_index", 1, "Check"),
		mock.call("Task", "serial_no", "search_index", 1, "Check"),
		mock.call("Task", "customer", "search_index", 1, "Check"),
	]
	assert site.frappe.db.updatedb.call_args_list == [
		mock.call("Serial No"),
		mock.call("Contact Phone"),
		mock.call("Task"),
		mock.call("Task"),
	]


def test_a_field_the_site_does_not_have_is_left_alone(site):
	site.frappe.get_meta.return_value.get_field.return_value = None

	assert module.apply_search_indexes() == []
	site.make_property_setter.assert_not_called()


@pytest.mark.parametrize("already", ["a setter", "an index"])
def test_a_field_that_has_a_setter_or_an_index_is_left_alone(site, already):
	if already == "a setter":
		site.frappe.db.exists.return_value = True
	else:
		site.frappe.get_meta.return_value.get_field.return_value.search_index = 1

	assert module.apply_search_indexes() == []

	site.make_property_setter.assert_not_called()
	site.frappe.db.updatedb.assert_not_called()


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]

	assert module.apply_search_indexes() == []
	site.make_property_setter.assert_not_called()


def test_the_item_search_index_is_turned_on_and_built_on_a_site_that_has_not_chosen(site):
	site.frappe.db.exists.return_value = True
	site.frappe.db.get_singles_dict.return_value = {"default_company": "Acme"}

	assert module.apply_search_indexes() == ["Item Search Index"]

	site.frappe.db.set_single_value.assert_called_once_with("Global Defaults", "enable_item_search_index", 1)
	site.build.assert_called_once_with()


@pytest.mark.parametrize("chosen", [0, 1])
def test_a_site_that_chose_the_item_search_index_on_or_off_keeps_its_choice(site, chosen):
	site.frappe.db.get_singles_dict.return_value = {"enable_item_search_index": chosen}

	module.turn_on_item_search_index()

	site.frappe.db.set_single_value.assert_not_called()
	site.build.assert_not_called()


def test_an_erpnext_without_the_item_search_index_is_left_alone(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	site.frappe.db.get_singles_dict.return_value = {}

	assert module.turn_on_item_search_index() is False

	site.frappe.db.set_single_value.assert_not_called()
