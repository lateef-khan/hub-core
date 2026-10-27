# License: MIT

import pytest

from hub_erp.ordering.rule import quantity_in_uom, quantity_to_order
from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.ordering.types.stock_levels import StockLevels


def part(order_point=60, reorder_qty=60, min_qty=0, must_be_whole=False):
	"""A level and a quantity of 60, such as 60 used over 60 days with 60 days of cover give."""
	return OrderPart("P1", "Dyaco", "Shelf A", order_point, reorder_qty, min_qty, must_be_whole)


def test_nothing_on_hand_and_nothing_on_the_way_orders_the_cover():
	assert quantity_to_order(part(), StockLevels()) == 60


def test_stock_at_the_order_point_orders_nothing():
	assert quantity_to_order(part(), StockLevels(actual=60)) == 0


def test_stock_just_below_the_order_point_orders_the_whole_cover():
	assert quantity_to_order(part(), StockLevels(actual=59)) == 60


@pytest.mark.parametrize(
	"on_the_way",
	[
		StockLevels(ordered=60),
		StockLevels(indented=60),
		StockLevels(on_draft_orders=60),
		StockLevels(ordered=20, indented=20, on_draft_orders=20),
	],
)
def test_what_is_on_the_way_counts_as_stock(on_the_way):
	assert quantity_to_order(part(), on_the_way) == 0


def test_a_backorder_that_stock_and_the_way_do_not_cover_adds_to_the_cover():
	assert quantity_to_order(part(), StockLevels(reserved=10)) == 70


def test_a_backorder_that_the_way_exactly_covers_orders_nothing():
	# The report's example: backorder 10, nothing on hand, 70 on the way, order point 60.
	assert quantity_to_order(part(), StockLevels(reserved=10, ordered=70)) == 0


def test_a_backorder_that_the_way_covers_adds_nothing_when_the_part_is_due():
	assert quantity_to_order(part(), StockLevels(reserved=10, ordered=69)) == 60


def test_a_backorder_that_stock_covers_adds_nothing_to_the_cover():
	assert quantity_to_order(part(), StockLevels(actual=100, reserved=50)) == 60


def test_only_the_part_of_a_backorder_that_is_not_covered_is_added():
	assert quantity_to_order(part(), StockLevels(actual=5, reserved=20, ordered=10)) == 65


def test_a_part_with_no_usage_orders_its_backorder():
	no_usage = part(order_point=0, reorder_qty=0)
	assert quantity_to_order(no_usage, StockLevels(reserved=10)) == 10


def test_a_part_with_no_usage_orders_a_backorder_of_5_when_nothing_is_on_hand_or_coming():
	assert quantity_to_order(part(order_point=0, reorder_qty=0), StockLevels(reserved=5)) == 5


def test_a_part_with_no_usage_and_no_backorder_orders_nothing():
	assert quantity_to_order(part(order_point=0, reorder_qty=0), StockLevels()) == 0


@pytest.mark.parametrize(
	"covered",
	[
		StockLevels(actual=10, reserved=10),
		StockLevels(reserved=10, ordered=10),
		StockLevels(reserved=10, indented=10),
	],
)
def test_a_backorder_of_a_part_with_no_usage_is_not_ordered_when_covered(covered):
	assert quantity_to_order(part(order_point=0, reorder_qty=0), covered) == 0


def test_the_quantity_is_raised_to_the_suppliers_minimum():
	assert quantity_to_order(part(min_qty=100), StockLevels()) == 100


def test_a_quantity_above_the_minimum_is_left_as_it_is():
	assert quantity_to_order(part(min_qty=50), StockLevels()) == 60


def test_the_minimum_applies_to_a_backorder_of_a_part_with_no_usage():
	assert quantity_to_order(part(order_point=0, reorder_qty=0, min_qty=25), StockLevels(reserved=10)) == 25


def test_a_part_that_is_not_due_is_not_raised_to_the_minimum():
	assert quantity_to_order(part(min_qty=100), StockLevels(actual=60)) == 0


@pytest.mark.parametrize(("cover", "expected"), [(2.3, 3), (2.0, 2), (0.1 * 3, 1)])
def test_a_unit_that_cannot_be_split_is_rounded_up_to_a_whole_one(cover, expected):
	assert (
		quantity_to_order(part(order_point=cover, reorder_qty=cover, must_be_whole=True), StockLevels())
		== expected
	)


def test_a_unit_that_can_be_split_keeps_its_fraction():
	assert quantity_to_order(part(order_point=2.3, reorder_qty=2.3), StockLevels()) == 2.3


def test_a_level_above_the_quantity_orders_back_up_to_the_level():
	"""The design report's example: level 50, quantity 20, projected 5. ERPNext's own reorder orders
	max(20, 50 - 5) = 45; ordering only the row quantity would leave the part below its level."""
	assert quantity_to_order(part(order_point=50, reorder_qty=20), StockLevels(actual=5)) == 45


def test_a_level_above_the_quantity_still_adds_an_uncovered_backorder_to_the_quantity():
	"""Projected -10: the quantity and the backorder make 20 + 10 = 30, and the way back to the level is 50 + 10 = 60."""
	assert quantity_to_order(part(order_point=50, reorder_qty=20), StockLevels(reserved=10)) == 60


def test_a_quantity_above_the_level_is_ordered_in_full():
	assert quantity_to_order(part(order_point=20, reorder_qty=50), StockLevels(actual=5)) == 50


def test_a_row_typed_by_hand_is_ordered_like_a_computed_one():
	# ERPNext default mode: the user typed a level of 20 and a quantity of 50, whatever the usage is.
	typed = part(order_point=20, reorder_qty=50)
	assert quantity_to_order(typed, StockLevels(actual=19)) == 50
	assert quantity_to_order(typed, StockLevels(actual=20)) == 0


@pytest.mark.parametrize(
	("quantity", "factor", "whole", "expected"),
	[
		(25, 10, False, 2.5),
		(25, 10, True, 3),
		(20, 10, True, 2),
		(25, None, True, 25),
		(1, 3, False, 0.333333333),
	],
)
def test_a_quantity_is_counted_in_the_uom_of_the_row_and_rounded_up_when_that_uom_cannot_be_split(
	quantity, factor, whole, expected
):
	assert quantity_in_uom(quantity, factor, whole) == expected
