# License: MIT

import sys
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.spec_attributes import values as module


def attribute(name, numeric=False, listed=()):
	return SimpleNamespace(
		name=name,
		numeric_values=numeric,
		from_range=0,
		to_range=10,
		increment=2,
		item_attribute_values=[SimpleNamespace(attribute_value=value) for value in listed],
	)


def row(attribute_name, value):
	return SimpleNamespace(get={"attribute": attribute_name, "attribute_value": value}.get)


@pytest.fixture
def erpnext():
	"""The ERP's two checks, as fakes that record the call. Nothing is thrown, so each test reads the calls."""
	checks = SimpleNamespace(validate_is_incremental=mock.Mock(), validate_item_attribute_value=mock.Mock())
	attributes = {
		"Size": attribute("Size", listed=["Small", "Large"]),
		"Power": attribute("Power", numeric=True),
	}
	modules = {
		"erpnext": mock.Mock(),
		"erpnext.controllers": mock.Mock(),
		"erpnext.controllers.item_variant": checks,
	}
	with (
		mock.patch.dict(sys.modules, modules),
		mock.patch.object(module, "frappe") as frappe,
	):
		frappe.get_cached_doc.side_effect = lambda doctype, name: attributes[name]
		frappe.throw.side_effect = ValueError
		yield SimpleNamespace(checks=checks, attributes=attributes)


def item(*rows):
	return SimpleNamespace(name="MTR-1", get=lambda table: list(rows))


def test_a_listed_attribute_is_checked_against_its_item_attribute_values(erpnext):
	module.validate_spec_values(item(row("Size", "Large")))
	erpnext.checks.validate_item_attribute_value.assert_called_once_with(
		["Small", "Large"], "Size", "Large", "MTR-1", from_variant=True
	)
	erpnext.checks.validate_is_incremental.assert_not_called()


def test_a_numeric_attribute_is_checked_against_its_range_and_increment(erpnext):
	module.validate_spec_values(item(row("Power", "4")))
	erpnext.checks.validate_is_incremental.assert_called_once_with(
		erpnext.attributes["Power"], "Power", "4", "MTR-1"
	)
	erpnext.checks.validate_item_attribute_value.assert_not_called()


@pytest.mark.parametrize("typed", ["4.0", "04", " 4.00 ", 4, 4.0])
def test_a_numeric_value_is_saved_in_one_form_so_equal_numbers_match(erpnext, typed):
	power = row("Power", typed)
	module.validate_spec_values(item(power))
	assert power.attribute_value == "4"
	erpnext.checks.validate_is_incremental.assert_called_once_with(
		erpnext.attributes["Power"], "Power", "4", "MTR-1"
	)


@pytest.mark.parametrize("typed", ["-0", "0.0", "-0.00"])
def test_a_zero_is_saved_as_0(erpnext, typed):
	power = row("Power", typed)
	module.validate_spec_values(item(power))
	assert power.attribute_value == "0"


@pytest.mark.parametrize("typed", ["abc", "nan", "inf"])
def test_a_numeric_value_that_is_not_a_number_is_refused(erpnext, typed):
	with pytest.raises(ValueError):
		module.validate_spec_values(item(row("Power", typed)))
	erpnext.checks.validate_is_incremental.assert_not_called()


def test_a_row_with_no_value_is_not_checked(erpnext):
	module.validate_spec_values(item(row("Size", None), row("Power", "")))
	erpnext.checks.validate_item_attribute_value.assert_not_called()
	erpnext.checks.validate_is_incremental.assert_not_called()
