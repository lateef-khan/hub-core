# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import registration as module

# Frappe's own lists of the field types that hold no value.
LAYOUT = ("Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading")
TABLES = ("Table", "Table MultiSelect")


@pytest.fixture(autouse=True)
def frappe_types():
	with (
		mock.patch.object(module, "no_value_fields", LAYOUT),
		mock.patch.object(module, "table_fields", TABLES),
	):
		yield


def field(**values):
	return SimpleNamespace(
		**{
			"fieldname": "dealer",
			"fieldtype": "Data",
			"hidden": 0,
			"read_only": 0,
			"permlevel": 0,
			"reqd": 0,
			"allow_in_quick_entry": 0,
			**values,
		}
	)


def test_a_mandatory_field_a_company_added_is_in_the_dialog():
	assert module.is_extra_field(field(reqd=1))


def test_a_field_marked_allow_in_quick_entry_is_in_the_dialog():
	assert module.is_extra_field(field(allow_in_quick_entry=1))


def test_a_field_that_is_neither_is_not():
	assert not module.is_extra_field(field())


@pytest.mark.parametrize("fieldname", ["serial_no", "item_code", "customer", "company"])
def test_what_the_dialog_asks_for_itself_is_not_listed_again(fieldname):
	assert not module.is_extra_field(field(fieldname=fieldname, reqd=1))


@pytest.mark.parametrize(
	"changed",
	[
		{"hidden": 1},
		{"read_only": 1},
		{"permlevel": 1},
		{"fieldtype": "Section Break"},
		{"fieldtype": "Table"},
	],
)
def test_a_field_a_person_cannot_type_is_not_in_the_dialog(changed):
	assert not module.is_extra_field(field(reqd=1, **changed))


def test_a_serial_still_in_stock_is_not_taken_over():
	unit = mock.Mock(item_code="SR-TREADMILL", warehouse="Stores - SC", customer=None)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.return_value = unit
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._take_over("SR-STOCK-1", "Jane Alvarez", "SR-TREADMILL", {})
		frappe.throw.assert_called_once_with("SR-STOCK-1 is still in stock. Check the number.")
	unit.save.assert_not_called()
