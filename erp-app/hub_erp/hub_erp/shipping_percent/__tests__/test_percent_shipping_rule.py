# License: MIT
"""A Shipping Rule band that charges a percent of the net total, on a stand-in for the ERP's Shipping Rule.

`ErpnextShippingRule` copies the two methods the extension touches from the ERP (`erpnext/accounts/doctype/
shipping_rule/shipping_rule.py`, v16.50.0), so a band with a fixed amount is checked against the ERP's own answer.
The money in each test is worked by hand from the old price list: 15% of a 250.00 net total is 37.50.
"""

import types

import pytest

from hub_erp.shipping_percent import percent_shipping_rule as module


class ErpnextShippingRule:
	"""The ERP's `get_shipping_amount_from_rules`, and a `validate` that does nothing of its own."""

	def __init__(self, calculate_based_on, *conditions):
		self.calculate_based_on = calculate_based_on
		self.conditions = list(conditions)

	def get(self, fieldname):
		return getattr(self, fieldname)

	def validate(self):
		pass

	def get_shipping_amount_from_rules(self, value):
		for condition in self.get("conditions"):
			if not condition.to_value or (condition.from_value <= value <= condition.to_value):
				return condition.shipping_amount

		return 0.0


class Rule(module.PercentShippingRule, ErpnextShippingRule):
	pass


class Band(types.SimpleNamespace):
	"""A Shipping Rule Condition row: a Document, so it answers `get`."""

	def get(self, fieldname):
		return getattr(self, fieldname)


def band(from_value, to_value, amount=0.0, percent=0.0):
	return Band(
		from_value=from_value, to_value=to_value, shipping_amount=amount, shipping_percent=percent, idx=1
	)


@pytest.fixture(autouse=True)
def frappe_refuses():
	"""`frappe.throw` raises, so a test sees a refusal and its message."""
	module.frappe.throw.side_effect = lambda message, *args, **kwargs: (_ for _ in ()).throw(
		ValueError(message)
	)
	yield
	module.frappe.throw.side_effect = None


def tiered_rule():
	"""Up to 10 is 5.00, to 20 is 8.00, to 50 is 10.00, to 100 is 15.00, over 100 is 15% of the net total."""
	return Rule(
		"Net Total",
		band(0, 10, amount=5),
		band(10.01, 20, amount=8),
		band(20.01, 50, amount=10),
		band(50.01, 100, amount=15),
		band(100.01, 0, percent=15),
	)


def test_a_band_with_a_fixed_amount_charges_it_as_erpnext_does():
	assert tiered_rule().get_shipping_amount_from_rules(35.0) == 10


def test_the_band_with_a_percent_charges_that_percent_of_the_net_total():
	assert tiered_rule().get_shipping_amount_from_rules(250.0) == 37.5


def test_the_percent_is_rounded_to_cents():
	assert tiered_rule().get_shipping_amount_from_rules(100.07) == 15.01


def test_a_half_cent_rounds_up():
	rule = Rule("Net Total", band(0, 0, percent=15))

	assert rule.get_shipping_amount_from_rules(100.30) == 15.05


def test_an_empty_cart_with_no_total_yet_charges_nothing():
	"""A cart emptied of its last item has a net total of None, not 0 (the update_cart 500 on /cart)."""
	rule = Rule(
		"Net Total", band(0.01, 10, amount=5), band(10.01, 100, amount=15), band(100.01, 0, percent=15)
	)

	assert rule.get_shipping_amount_from_rules(None) == 0.0


def test_a_net_total_in_no_band_charges_nothing():
	rule = Rule("Net Total", band(10, 20, amount=8))

	assert rule.get_shipping_amount_from_rules(5.0) == 0.0


def test_a_band_with_a_fixed_amount_and_a_percent_is_refused():
	rule = Rule("Net Total", band(0, 0, amount=5, percent=15))

	with pytest.raises(ValueError, match="Shipping Amount and a Shipping %"):
		rule.validate()


def test_a_percent_on_a_rule_that_is_not_by_net_total_is_refused():
	rule = Rule("Net Weight", band(0, 0, percent=15))

	with pytest.raises(ValueError, match="Net Total"):
		rule.validate()


def test_a_negative_percent_is_refused():
	rule = Rule("Net Total", band(0, 0, percent=-5))

	with pytest.raises(ValueError, match="cannot be negative"):
		rule.validate()


def test_the_rule_of_the_old_price_list_saves():
	tiered_rule().validate()
