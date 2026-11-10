# License: MIT

from unittest import mock

import pytest

from hub_erp.service import phone_index as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_property_setter") as make_property_setter,
	):
		frappe.db.exists.return_value = False
		frappe.get_meta.return_value.get_field.return_value.search_index = 0
		yield mock.Mock(frappe=frappe, make_property_setter=make_property_setter)


def test_the_phone_of_a_contact_row_is_indexed_through_a_property_setter_and_its_column_is_brought_up_to_it(
	site,
):
	assert module.apply_phone_index() == ["contact phone index"]

	site.make_property_setter.assert_called_once_with("Contact Phone", "phone", "search_index", 1, "Check")
	site.frappe.db.updatedb.assert_called_once_with("Contact Phone")


@pytest.mark.parametrize("already", ["a setter", "an index"])
def test_a_site_that_has_a_setter_or_an_index_is_left_alone(site, already):
	if already == "a setter":
		site.frappe.db.exists.return_value = True
	else:
		site.frappe.get_meta.return_value.get_field.return_value.search_index = 1

	assert module.apply_phone_index() == []

	site.make_property_setter.assert_not_called()
	site.frappe.db.updatedb.assert_not_called()
