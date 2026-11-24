# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import property_setter_once as module
from hub_erp.shared.property_setter_once import make_property_setter_once

FLAG = ("Serial No", "customer", "in_global_search", "Check", "1")
FLAG_NAME = "Serial No-customer-in_global_search"


@pytest.fixture
def site():
	"""A site with Property Setters and site defaults, which start empty."""
	with mock.patch.object(module, "frappe") as frappe:
		setters, defaults = set(), {}
		frappe.db.exists.side_effect = lambda _doctype, name: name in setters
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		frappe.get_doc.side_effect = lambda values: mock.Mock(
			insert=lambda: setters.add(
				f"{values['doc_type']}-{values['field_name'] or 'main'}-{values['property']}"
			)
		)
		frappe.setters, frappe.defaults = setters, defaults
		yield frappe


def test_a_field_setter_that_is_not_there_is_made(site):
	assert make_property_setter_once(*FLAG) is True
	site.get_doc.assert_called_once_with(
		{
			"doctype": "Property Setter",
			"doctype_or_field": "DocField",
			"doc_type": "Serial No",
			"field_name": "customer",
			"property": "in_global_search",
			"property_type": "Check",
			"value": "1",
		}
	)
	assert FLAG_NAME in site.setters


def test_a_doctype_setter_is_named_main_and_has_no_field(site):
	assert make_property_setter_once("RMA", None, "show_name_in_global_search", "Check", "1") is True
	assert "RMA-main-show_name_in_global_search" in site.setters
	made = site.get_doc.call_args.args[0]
	assert (made["doctype_or_field"], made["field_name"]) == ("DocType", None)


def test_a_setter_that_is_there_is_left_as_it_is(site):
	site.setters.add(FLAG_NAME)

	assert make_property_setter_once(*FLAG) is False
	site.get_doc.assert_not_called()


def test_a_setter_staff_deleted_after_it_was_made_is_not_made_again(site):
	"""Unticking "In Global Search" in Customize Form deletes the setter, because 0 is the field's own value."""
	assert make_property_setter_once(*FLAG) is True
	site.setters.discard(FLAG_NAME)
	site.get_doc.reset_mock()

	assert make_property_setter_once(*FLAG) is False
	site.get_doc.assert_not_called()


def test_a_setter_that_is_already_there_counts_as_made_so_it_is_not_made_again_once_staff_delete_it(site):
	"""A site that had the setter before the site default existed."""
	site.setters.add(FLAG_NAME)
	make_property_setter_once(*FLAG)
	site.setters.discard(FLAG_NAME)

	assert make_property_setter_once(*FLAG) is False
	site.get_doc.assert_not_called()


def test_each_setter_is_remembered_by_itself(site):
	make_property_setter_once(*FLAG)
	site.setters.discard(FLAG_NAME)

	assert make_property_setter_once("RMA", "customer", "in_global_search", "Check", "1") is True
