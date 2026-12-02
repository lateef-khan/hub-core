# License: MIT

from datetime import date, datetime

import pytest

from hub_erp.retiring import rule as module
from hub_erp.retiring.types.order_line import OrderLine
from hub_erp.retiring.types.shortfall import Shortfall

TODAY = date(2026, 10, 19)


@pytest.mark.parametrize(
	("end_of_life", "expected"),
	[
		(None, False),
		("", False),
		("0000-00-00", False),
		(date(2099, 12, 31), False),
		(date(2026, 10, 20), False),
		# The ERP refuses an Item from the day of its End of Life (`getdate(end_of_life) <= today`).
		(date(2026, 10, 19), True),
		(date(2026, 10, 18), True),
		("2026-10-18", True),
		("2026-10-20", False),
		(datetime(2026, 10, 18, 9, 30), True),
	],
)
def test_an_end_of_life_is_past_from_its_own_day(end_of_life, expected):
	assert module.is_past_end_of_life(end_of_life, TODAY) is expected


@pytest.mark.parametrize(
	("is_purchase_item", "end_of_life", "expected"),
	[
		(1, None, True),
		(1, date(2099, 12, 31), True),
		(0, None, False),
		(0, date(2099, 12, 31), False),
		(1, date(2026, 10, 18), False),
		(0, date(2026, 10, 18), False),
	],
)
def test_a_part_is_orderable_with_allow_purchase_on_and_before_its_end_of_life(
	is_purchase_item, end_of_life, expected
):
	assert module.is_orderable(is_purchase_item, end_of_life, TODAY) is expected


def line(row, quantity, item_code="P1", warehouse="Shelf A"):
	return OrderLine(row, item_code, warehouse, quantity)


def test_a_line_within_the_free_stock_is_not_short():
	# 10 on hand, 4 promised to other orders: 6 are free.
	assert module.shortfalls([line(1, 6)], {("P1", "Shelf A"): 10 - 4}) == []


def test_a_line_one_over_the_free_stock_is_short_and_says_how_much_is_free():
	assert module.shortfalls([line(1, 7)], {("P1", "Shelf A"): 10 - 4}) == [
		Shortfall("P1", "Shelf A", 7, 6, (1,))
	]


def test_two_lines_of_one_part_in_one_warehouse_take_the_stock_together():
	# 4 + 3 = 7 against 6 free: each line fits alone, the pair does not.
	assert module.shortfalls([line(1, 4), line(2, 3)], {("P1", "Shelf A"): 6}) == [
		Shortfall("P1", "Shelf A", 7, 6, (1, 2))
	]


def test_the_same_part_in_two_warehouses_is_checked_in_each():
	free = {("P1", "Shelf A"): 5, ("P1", "Shelf B"): 2}
	assert module.shortfalls([line(1, 5), line(2, 3, warehouse="Shelf B")], free) == [
		Shortfall("P1", "Shelf B", 3, 2, (2,))
	]


def test_a_part_with_no_bin_has_nothing_free():
	assert module.shortfalls([line(1, 1)], {}) == [Shortfall("P1", "Shelf A", 1, 0, (1,))]


def test_stock_reserved_beyond_what_is_on_hand_counts_as_none_free_not_less_than_none():
	assert module.shortfalls([line(1, 1)], {("P1", "Shelf A"): -3}) == [
		Shortfall("P1", "Shelf A", 1, 0, (1,))
	]


def test_a_rounding_crumb_does_not_make_a_line_short():
	assert module.shortfalls([line(1, 0.1 + 0.2)], {("P1", "Shelf A"): 0.3}) == []
