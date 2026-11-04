# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.service.contractors import pricing as module


@pytest.fixture(autouse=True)
def translate():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


# The worked example of the design (section 14.6): a visit fee of $49 and $95 an hour, a
# 1.5 hour visit, is $191.50.
@pytest.mark.parametrize(
	("method", "fee", "rate", "hours", "expected"),
	[
		(module.FEE_AND_HOURS, 49, 95, 1.5, 191.5),
		(module.PER_HOUR, None, 110, 1.5, 165),
		(module.FLAT_PER_VISIT, 150, None, 1.5, 150),
		(module.FLAT_PER_VISIT, 150, 95, 3, 150),
	],
)
def test_the_estimate_follows_the_contractors_labor_pricing(method, fee, rate, hours, expected):
	assert module.estimate(method, fee, rate, hours) == expected


@pytest.mark.parametrize(
	("method", "fee", "rate"),
	[
		(module.FEE_AND_HOURS, None, 95),
		(module.FEE_AND_HOURS, 49, None),
		(module.PER_HOUR, 49, None),
		(module.FLAT_PER_VISIT, None, 95),
		("", 49, 95),
	],
)
def test_there_is_no_estimate_without_a_pricing_or_an_amount_it_needs(method, fee, rate):
	assert module.estimate(method, fee, rate, 1) is None


def test_a_fee_of_0_is_a_price():
	assert module.estimate(module.FEE_AND_HOURS, 0, 95, 2) == 190


def test_the_pricing_and_the_estimate_in_words():
	assert (
		module.pricing_text(module.FEE_AND_HOURS, "$49.00", "$95.00") == "Visit fee $49.00 + $95.00 per hour"
	)
	assert module.pricing_text(module.FLAT_PER_VISIT, "$150.00", "") == "$150.00 per visit"
	assert module.pricing_text(module.PER_HOUR, "", "$110.00") == "$110.00 per hour"
	assert (
		module.pricing_text(module.PER_HOUR, "$49.00", "")
		== "Per hour: no price on the contractor's Price List"
	)
	assert module.pricing_text("", "$49.00", "$95.00") == ""
	assert (
		module.estimate_basis(module.FEE_AND_HOURS, "$49.00", "$95.00", 1.5)
		== "Visit fee $49.00 + 1.5 h × $95.00"
	)
	assert module.estimate_basis(module.PER_HOUR, "", "$110.00", 2.0) == "2 h × $110.00"
	assert module.estimate_basis(module.FLAT_PER_VISIT, "$150.00", "", 1) == "Flat $150.00"


def price(
	rate, supplier="", valid_from=None, valid_upto=None, price_list="Contractors 1", item_code="Visit fee"
):
	return {
		"price_list": price_list,
		"item_code": item_code,
		"price_list_rate": rate,
		"supplier": supplier,
		"valid_from": valid_from,
		"valid_upto": valid_upto,
	}


TODAY = date(2026, 10, 27)


def test_a_price_made_for_the_supplier_wins_over_one_for_every_supplier():
	prices = [price(60), price(49, supplier="FixRight"), price(55, supplier="Other")]
	assert (
		module.choose_price(prices, "Contractors 1", "Visit fee", "FixRight", TODAY)["price_list_rate"] == 49
	)
	assert (
		module.choose_price(prices, "Contractors 1", "Visit fee", "Someone", TODAY)["price_list_rate"] == 60
	)


def test_only_a_price_valid_on_the_day_counts_and_the_latest_start_wins():
	prices = [
		price(40, valid_upto=date(2026, 10, 26)),
		price(45, valid_from=date(2026, 1, 1)),
		price(49, valid_from=date(2026, 10, 1)),
		price(70, valid_from=date(2026, 11, 1)),
	]
	assert (
		module.choose_price(prices, "Contractors 1", "Visit fee", "FixRight", TODAY)["price_list_rate"] == 49
	)


def test_no_price_on_the_list_or_for_the_item_is_none():
	prices = [price(49, price_list="Other list"), price(95, item_code="Labor hour")]
	assert module.choose_price(prices, "Contractors 1", "Visit fee", "FixRight", TODAY) is None


# The lines each pay type puts on the Purchase Order are tested through the order (test_purchase_order.py).
@pytest.mark.parametrize(
	("method", "fee", "rate", "hours"),
	[
		(module.FEE_AND_HOURS, None, 95, 1),
		(module.PER_HOUR, 49, None, 1),
		("", 49, 95, 1),
		(module.PER_HOUR, None, 95, 0),
	],
)
def test_there_is_no_order_without_a_pricing_a_price_it_needs_or_hours_to_pay(method, fee, rate, hours):
	assert module.order_lines(method, fee, rate, hours) is None


@pytest.mark.parametrize(
	("estimate", "cap", "above"),
	[(191.5, 150, True), (150, 150, False), (191.5, 0, False), (None, 150, False)],
)
def test_an_estimate_is_above_a_cap_only_when_the_cap_is_set_and_the_estimate_passes_it(estimate, cap, above):
	assert module.above_cap(estimate, cap) is above
