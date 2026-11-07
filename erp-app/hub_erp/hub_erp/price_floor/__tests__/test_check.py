# License: MIT
"""The `validate` hook of Sales Order and Quotation, with ERPNext's side (which rules match a line, and what a price
list says) played by the test. The same chain runs against real ERPNext in `test_live_price_floor.py`."""

from unittest import mock

import pytest

from hub_erp.price_floor import check as module


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class Row(dict):
	__getattr__ = dict.get

	def precision(self, _fieldname):
		return 2


class Order:
	def __init__(self, *rows, is_return=0, doctype="Sales Order", order_type="Sales", before=None):
		self.items, self.is_return, self.doctype, self.currency = list(rows), is_return, doctype, "USD"
		self.order_type, self.before = order_type, before

	def get_doc_before_save(self):
		return self.before

	def get(self, fieldname):
		return getattr(self, fieldname)


def line(idx=1, net_rate=30.0, **values):
	return Row(
		{
			"idx": idx,
			"name": f"row-{idx}",
			"item_code": "BOLT",
			"net_rate": net_rate,
			"rate": net_rate,
			**values,
		}
	)


RULE = {"name": "PRLE-1", "floor_price_list": "Dealer", "block_below_floor": 1}


@pytest.fixture
def site():
	"""`rules` is what ERPNext matches to every line; `prices` is each price list's price for the item; `roles` are
	the roles of the user who saves."""
	rules, prices, roles = [RULE], {"Dealer": 40.0}, []
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value, _precision=None: float(value or 0)),
		mock.patch.object(
			module, "fmt_money", side_effect=lambda value, currency=None: f"{value:.2f} {currency}"
		),
		mock.patch.object(module.matching, "has_floor_rules", side_effect=lambda: bool(rules)),
		mock.patch.object(module.matching, "floor_rules", side_effect=lambda _doc, _row: rules),
		mock.patch.object(
			module.list_price,
			"rate_on_list",
			side_effect=lambda price_list, _doc, _row: prices.get(price_list),
		),
		mock.patch.object(module.settings, "override_role", side_effect=lambda: "Price Overrider"),
	):
		frappe.throw.side_effect = Refused
		frappe.get_roles.side_effect = lambda: roles
		yield frappe, rules, prices, roles


def test_a_line_below_the_floor_stops_the_save_and_the_message_gives_row_price_and_floor(site):
	frappe, _rules, _prices, _roles = site
	with pytest.raises(Refused):
		module.check_floor(Order(line(idx=2, net_rate=30.0)))
	message = frappe.throw.call_args.args[0]
	assert "Row 2" in message
	assert "BOLT" in message
	assert "30.00 USD" in message
	assert "40.00 USD" in message
	assert "Dealer" in message


def test_a_web_shop_cart_below_the_floor_is_refused_without_naming_the_floor_price_list_or_rule(site):
	frappe, *_ = site
	with pytest.raises(Refused):
		module.check_floor(Order(line(net_rate=30.0), doctype="Quotation", order_type="Shopping Cart"))

	message = frappe.throw.call_args.args[0]
	assert "BOLT" in message
	assert "40.00" not in message
	assert "Dealer" not in message
	assert "PRLE-1" not in message


def test_a_line_at_the_floor_is_let_through(site):
	frappe, *_ = site
	module.check_floor(Order(line(net_rate=40.0)))
	frappe.throw.assert_not_called()


def test_every_line_below_the_floor_is_named_in_the_one_message(site):
	frappe, *_ = site
	with pytest.raises(Refused):
		module.check_floor(
			Order(line(idx=1, net_rate=30.0), line(idx=2, net_rate=45.0), line(idx=3, net_rate=10.0))
		)
	message = frappe.throw.call_args.args[0]
	assert "Row 1" in message
	assert "Row 3" in message
	assert "Row 2" not in message


def test_a_rule_that_does_not_block_only_warns(site):
	frappe, rules, *_ = site
	rules[:] = [{**RULE, "block_below_floor": 0}]
	module.check_floor(Order(line(idx=4, net_rate=30.0)))
	frappe.throw.assert_not_called()
	assert "Row 4" in frappe.msgprint.call_args.args[0]


def test_a_user_with_the_override_role_may_go_below_the_floor(site):
	frappe, _rules, _prices, roles = site
	roles.append("Price Overrider")
	module.check_floor(Order(line(net_rate=30.0)))
	frappe.throw.assert_not_called()
	frappe.msgprint.assert_not_called()


@pytest.mark.parametrize(
	"skipped",
	[
		line(given_under_warranty=1, net_rate=0.0),
		line(is_free_item=1, net_rate=0.0),
		line(item_code=None),
	],
)
def test_warranty_free_lines_free_items_and_lines_with_no_item_are_left_alone(site, skipped):
	frappe, *_ = site
	module.check_floor(Order(skipped))
	frappe.throw.assert_not_called()


def test_a_return_is_left_alone(site):
	frappe, *_ = site
	module.check_floor(Order(line(net_rate=-30.0), is_return=1))
	frappe.throw.assert_not_called()


def test_an_item_with_no_price_on_the_floor_list_has_no_floor(site):
	frappe, _rules, prices, _roles = site
	prices.clear()
	module.check_floor(Order(line(net_rate=1.0)))
	frappe.throw.assert_not_called()


def test_a_line_that_no_floor_rule_matches_is_left_alone(site):
	frappe, rules, *_ = site
	rules.clear()
	module.check_floor(Order(line(net_rate=1.0)))
	frappe.throw.assert_not_called()


def test_after_a_submit_a_line_that_was_not_repriced_is_not_held_to_the_floor_again(site):
	frappe, *_ = site
	module.check_changed_lines(Order(line(idx=1, net_rate=30.0), before=Order(line(idx=1, net_rate=30.0))))
	frappe.throw.assert_not_called()


def test_after_a_submit_a_line_repriced_below_the_floor_is_refused(site):
	frappe, *_ = site
	with pytest.raises(Refused):
		module.check_changed_lines(
			Order(line(idx=1, net_rate=30.0), before=Order(line(idx=1, net_rate=90.0)))
		)
	assert "Row 1" in frappe.throw.call_args.args[0]


def test_after_a_submit_a_new_line_below_the_floor_is_refused_and_the_old_one_is_not_named(site):
	frappe, *_ = site
	with pytest.raises(Refused):
		module.check_changed_lines(
			Order(
				line(idx=1, net_rate=30.0),
				line(idx=2, net_rate=30.0),
				before=Order(line(idx=1, net_rate=30.0)),
			)
		)
	message = frappe.throw.call_args.args[0]
	assert "Row 2" in message
	assert "Row 1" not in message
