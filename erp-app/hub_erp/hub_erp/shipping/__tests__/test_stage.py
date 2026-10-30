# License: MIT
"""The stage rules come from the design (data/hubcore-ship-board-design, section 4.1) and ERPNext 16's own fields:
`status`, `per_delivered`, a Sales Order Item's `stock_reserved_qty` (reserved minus delivered) and a draft Delivery
Note line's `against_sales_order`."""

import pytest

from hub_erp.shipping.stage import (
	BACK_ORDERED,
	NOT_IN_QUEUE,
	ON_HOLD,
	PICKING,
	READY,
	SHIPPED,
	queue_order,
	ship_stage,
)
from hub_erp.shipping.types.order_line import OrderLine
from hub_erp.shipping.types.order_state import OrderState


def order(*lines, docstatus=1, status="To Deliver and Bill", per_delivered=0, draft=False):
	return OrderState(
		docstatus=docstatus,
		status=status,
		per_delivered=per_delivered,
		has_draft_delivery=draft,
		lines=tuple(OrderLine(pending, reserved) for pending, reserved in lines),
	)


@pytest.mark.parametrize(
	"state",
	[
		order((5, 5), docstatus=0, status="Draft"),
		order((5, 5), docstatus=2, status="Cancelled"),
		order((5, 5), status="Closed"),
		# Only non-stock lines: nothing to pick.
		order(),
	],
)
def test_an_order_with_nothing_to_ship_is_not_in_the_queue(state):
	assert ship_stage(state, part_shipments=False) == NOT_IN_QUEUE


def test_a_held_order_is_on_hold_even_with_its_stock_reserved():
	assert ship_stage(order((5, 5), status="On Hold"), part_shipments=False) == ON_HOLD


def test_a_fully_delivered_order_is_shipped():
	assert ship_stage(order((0, 0), status="To Bill", per_delivered=100), part_shipments=False) == SHIPPED


def test_an_order_with_a_draft_delivery_note_is_picking():
	assert ship_stage(order((5, 5), draft=True), part_shipments=False) == PICKING


def test_an_order_whose_every_stock_line_is_reserved_is_ready():
	assert ship_stage(order((5, 5), (2, 2)), part_shipments=False) == READY


def test_a_partly_delivered_line_needs_only_the_rest_reserved():
	# 5 ordered, 3 delivered: ERPNext's stock_reserved_qty is what is held for the 2 still to ship.
	assert ship_stage(order((2, 2), per_delivered=60), part_shipments=False) == READY


def test_one_short_line_keeps_the_order_back_ordered():
	assert ship_stage(order((5, 5), (2, 1)), part_shipments=False) == BACK_ORDERED


def test_with_part_shipments_a_partly_reserved_order_is_ready():
	assert ship_stage(order((5, 5), (2, 0)), part_shipments=True) == READY


def test_with_part_shipments_an_order_with_nothing_reserved_is_still_back_ordered():
	assert ship_stage(order((5, 0), (2, 0)), part_shipments=True) == BACK_ORDERED


def test_the_queue_lists_priority_orders_first_then_the_oldest_delivery_date():
	keys = {
		"late priority": queue_order(True, "2026-11-05", "SO-3"),
		"early": queue_order(False, "2026-10-20", "SO-1"),
		"later": queue_order(False, "2026-10-28", "SO-2"),
		"no date": queue_order(False, None, "SO-4"),
	}
	assert sorted(keys, key=keys.get) == ["late priority", "early", "later", "no date"]
