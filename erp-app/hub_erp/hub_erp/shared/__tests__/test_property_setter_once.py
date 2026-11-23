# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import property_setter_once as module
from hub_erp.shared.property_setter_once import make_property_setter_once


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = False
		yield frappe


def test_a_field_setter_that_is_not_there_is_made(frappe):
	assert make_property_setter_once("Serial No", "customer", "in_global_search", "Check", "1") is True
	frappe.db.exists.assert_called_once_with("Property Setter", "Serial No-customer-in_global_search")
	frappe.get_doc.assert_called_once_with(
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
	frappe.get_doc.return_value.insert.assert_called_once_with()


def test_a_doctype_setter_is_named_main_and_has_no_field(frappe):
	assert make_property_setter_once("RMA", None, "show_name_in_global_search", "Check", "1") is True
	frappe.db.exists.assert_called_once_with("Property Setter", "RMA-main-show_name_in_global_search")
	made = frappe.get_doc.call_args.args[0]
	assert (made["doctype_or_field"], made["field_name"]) == ("DocType", None)


def test_a_setter_that_is_there_is_left_as_it_is(frappe):
	frappe.db.exists.return_value = True

	assert make_property_setter_once("Serial No", "customer", "in_global_search", "Check", "1") is False
	frappe.get_doc.assert_not_called()
