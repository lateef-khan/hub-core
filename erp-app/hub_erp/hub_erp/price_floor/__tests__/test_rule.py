# License: MIT
"""Worked examples of the floor rule: a price list of 70.00 and a line typed at 60.00 is below it."""

import pytest

from hub_erp.price_floor import rule
from hub_erp.price_floor.types.floor import Floor

DEALER_BLOCKING = Floor(rule="PRLE-1", price_list="Dealer", price=70.0, block=True)
WHOLESALE_WARNING = Floor(rule="PRLE-2", price_list="Wholesale", price=90.0, block=False)


def test_a_rate_below_the_floor_breaks_it():
	assert rule.breach(60.0, [DEALER_BLOCKING]) == DEALER_BLOCKING


@pytest.mark.parametrize("rate", [70.0, 95.5])
def test_a_rate_at_or_above_the_floor_is_fine(rate):
	assert rule.breach(rate, [DEALER_BLOCKING]) is None


def test_a_line_that_no_rule_gives_a_floor_to_is_fine():
	assert rule.breach(0.0, []) is None


def test_a_rate_between_a_blocking_floor_and_a_warning_floor_breaks_only_the_warning_one():
	assert rule.breach(80.0, [DEALER_BLOCKING, WHOLESALE_WARNING]) == WHOLESALE_WARNING


def test_a_rate_below_both_names_the_blocking_floor():
	assert rule.breach(60.0, [WHOLESALE_WARNING, DEALER_BLOCKING]) == DEALER_BLOCKING


def test_of_two_blocking_floors_the_higher_one_is_named():
	higher = Floor(rule="PRLE-3", price_list="Reseller", price=85.0, block=True)
	assert rule.breach(60.0, [DEALER_BLOCKING, higher]) == higher
