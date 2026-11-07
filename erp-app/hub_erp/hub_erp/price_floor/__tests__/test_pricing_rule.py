# License: MIT

from unittest import mock

import pytest

from hub_erp.price_floor import pricing_rule as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class Rule(dict):
	__getattr__ = dict.get


@pytest.fixture
def frappe():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = Refused
		yield frappe


def test_a_floor_on_a_rule_that_does_not_validate_the_applied_rule_is_refused(frappe):
	with pytest.raises(Refused):
		module.check_floor_rule(Rule(floor_price_list="Dealer", validate_applied_rule=0))
	assert "Validate Applied Rule" in frappe.throw.call_args.args[0]


@pytest.mark.parametrize(
	"values",
	[
		{"floor_price_list": "Dealer", "validate_applied_rule": 1},
		{"floor_price_list": None, "validate_applied_rule": 0},
		{"floor_price_list": None, "validate_applied_rule": 1},
	],
)
def test_the_other_rules_are_let_through(frappe, values):
	module.check_floor_rule(Rule(values))
	frappe.throw.assert_not_called()
