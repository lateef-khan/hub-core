# License: MIT
"""Which floor list an order has, with ERPNext's Price List records played by the test."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.price_floor import floor_list as module


@pytest.fixture
def price_lists():
	"""Each Price List's fields, as `frappe.get_cached_value` reads them."""
	lists = {
		"Retail": {"enabled": 1, "floor_price_list": "Dealer"},
		"Dealer": {"enabled": 1, "floor_price_list": "Dealer"},
		"Wholesale": {"enabled": 1, "floor_price_list": None},
	}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_cached_value.side_effect = lambda _doctype, name, field: lists[name][field]
		yield lists


def order(price_list):
	return SimpleNamespace(selling_price_list=price_list, get=lambda field: price_list)


def test_an_order_on_a_list_with_a_floor_has_that_floor(price_lists):
	assert module.of(order("Retail")) == "Dealer"


def test_an_order_on_a_list_with_no_floor_has_no_floor(price_lists):
	assert module.of(order("Wholesale")) is None


def test_an_order_with_no_price_list_has_no_floor(price_lists):
	assert module.of(order(None)) is None


def test_a_disabled_floor_list_is_no_floor(price_lists):
	price_lists["Dealer"]["enabled"] = 0
	assert module.of(order("Retail")) is None
