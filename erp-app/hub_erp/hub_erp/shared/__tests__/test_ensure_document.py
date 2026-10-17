# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import ensure_document as module
from hub_erp.shared.ensure_document import CREATED, UPDATED, ensure_document, same_value


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe


def test_a_document_that_is_not_there_is_made(frappe):
	frappe.db.exists.return_value = False
	assert ensure_document("Price List", "Retail", {"price_list_name": "Retail", "selling": 1}) == CREATED
	frappe.get_doc.assert_called_once_with(
		{"doctype": "Price List", "price_list_name": "Retail", "selling": 1}
	)
	frappe.get_doc.return_value.insert.assert_called_once_with()


def test_a_document_that_has_every_value_is_not_saved(frappe):
	frappe.db.exists.return_value = True
	frappe.db.get_value.return_value = {"enabled": 1, "currency": "USD"}
	assert ensure_document("Price List", "Retail", {"enabled": 1, "currency": "USD"}) is None
	frappe.get_doc.assert_not_called()


def test_only_the_fields_that_differ_are_saved(frappe):
	frappe.db.exists.return_value = True
	frappe.db.get_value.return_value = {"enabled": 0, "currency": "USD"}
	assert ensure_document("Price List", "Retail", {"enabled": 1, "currency": "USD"}) == UPDATED
	frappe.get_doc.return_value.update.assert_called_once_with({"enabled": 1})
	frappe.get_doc.return_value.save.assert_called_once_with()


@pytest.mark.parametrize(
	("stored", "wanted", "same"),
	[
		(None, "", True),
		(0, False, True),
		(1, True, True),
		(2.5, 2.5, True),
		(12.340000001, 12.34, True),
		("a", "b", False),
		(1, 0, False),
		(None, "x", False),
	],
)
def test_a_stored_value_counts_as_the_wanted_one_when_they_mean_the_same(stored, wanted, same):
	assert same_value(stored, wanted) is same
