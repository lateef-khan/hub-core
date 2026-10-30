# License: MIT

from hub_erp.shipping.fill import can_fill, stock_needed
from hub_erp.shipping.types.reserve_line import ReserveLine


def line(qty, item="BOLT", warehouse="Bin A", reservable=True):
	return ReserveLine(item, warehouse, qty, reservable)


def test_two_lines_of_one_part_in_one_bin_need_their_sum():
	assert stock_needed([line(2), line(3), line(1, warehouse="Bin B")]) == {
		("BOLT", "Bin A"): 5,
		("BOLT", "Bin B"): 1,
	}


def test_an_order_is_filled_only_when_every_part_has_enough_free_stock():
	needed = stock_needed([line(5), line(2, item="NUT")])
	assert can_fill(needed, {("BOLT", "Bin A"): 5, ("NUT", "Bin A"): 2})
	assert not can_fill(needed, {("BOLT", "Bin A"): 5, ("NUT", "Bin A"): 1})
	assert not can_fill(needed, {("BOLT", "Bin A"): 5})


def test_a_line_erpnext_will_not_reserve_means_the_order_cannot_be_filled():
	needed = stock_needed([line(5), line(1, reservable=False)])
	assert not can_fill(needed, {("BOLT", "Bin A"): 100})


def test_a_line_already_reserved_needs_nothing_more():
	assert stock_needed([line(0, reservable=False), line(2)]) == {("BOLT", "Bin A"): 2}
