# License: MIT
"""The stage rules come from the design (data/hubcore-ship-board-design, section 4.1) and the ERP version 16's own fields:
`status`, `per_delivered`, a Sales Order Item's `stock_reserved_qty` (reserved minus delivered) and a draft Delivery
Note line's `against_sales_order`."""

import pytest

from hub_erp.shipping.stage import (
	AWAITING_PAYMENT,
	BACK_ORDERED,
	COLLECTED,
	NOT_IN_QUEUE,
	ON_HOLD,
	PICKING,
	READY,
	READY_FOR_PICKUP,
	SHIPPED,
	TYPE_STAGES,
	WITH_PARTNER,
	order_stage,
	queue_order,
	ship_stage,
	stage_for_type,
)
from hub_erp.shipping.types.order_line import OrderLine
from hub_erp.shipping.types.order_state import OrderState


def order(
	*lines,
	docstatus=1,
	status="To Deliver and Bill",
	per_delivered=0,
	draft=False,
	grand_total=0,
	rounded_total=0,
	terms=False,
	payment_status="Not Requested",
	advance_paid=0,
	invoiced=0,
	owed=0,
):
	return OrderState(
		docstatus=docstatus,
		status=status,
		per_delivered=per_delivered,
		has_draft_delivery=draft,
		lines=tuple(OrderLine(pending, reserved) for pending, reserved in lines),
		grand_total=grand_total,
		rounded_total=rounded_total,
		has_payment_terms=terms,
		advance_payment_status=payment_status,
		advance_paid=advance_paid,
		invoiced_total=invoiced,
		invoiced_outstanding=owed,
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
	# 5 ordered, 3 delivered: the ERP's stock_reserved_qty is what is held for the 2 still to ship.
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


def test_an_unpaid_order_that_must_pay_first_awaits_payment_even_with_its_stock_reserved():
	state = order((5, 5), grand_total=120, payment_status="Requested")
	assert ship_stage(state, part_shipments=False) == AWAITING_PAYMENT


def test_an_unpaid_order_with_nothing_reserved_awaits_payment_not_back_ordered():
	assert ship_stage(order((5, 0), grand_total=120), part_shipments=True) == AWAITING_PAYMENT


def test_a_free_order_needs_no_payment():
	# A warranty claim's order: every line free, so the Grand Total is 0.
	assert ship_stage(order((5, 5), grand_total=0), part_shipments=False) == READY


def test_a_credit_terms_customer_ships_first():
	state = order((5, 5), grand_total=120, terms=True)
	assert ship_stage(state, part_shipments=False) == READY


def test_a_fully_paid_order_is_ready():
	state = order((5, 5), grand_total=120, payment_status="Fully Paid", advance_paid=120)
	assert ship_stage(state, part_shipments=False) == READY


def test_a_payment_entry_that_covers_the_total_releases_an_order_whose_status_did_not_change():
	# A card taken by phone: the ERP adds it to advance_paid but leaves Advance Payment Status alone.
	state = order((5, 5), grand_total=120, payment_status="Not Requested", advance_paid=120)
	assert ship_stage(state, part_shipments=False) == READY


def test_a_part_paid_order_still_awaits_payment():
	state = order((5, 5), grand_total=120, payment_status="Partially Paid", advance_paid=60)
	assert ship_stage(state, part_shipments=False) == AWAITING_PAYMENT


def test_a_paid_order_with_stock_short_is_back_ordered():
	state = order((5, 2), grand_total=120, payment_status="Fully Paid", advance_paid=120)
	assert ship_stage(state, part_shipments=False) == BACK_ORDERED


def test_a_hold_comes_before_awaiting_payment():
	assert ship_stage(order((5, 5), grand_total=120, status="On Hold"), part_shipments=False) == ON_HOLD


def test_a_draft_delivery_note_does_not_move_an_unpaid_order_out_of_awaiting_payment():
	# "Ship items" or Create > Delivery Note saved a draft before the order was paid.
	assert ship_stage(order((5, 5), grand_total=120, draft=True), part_shipments=False) == AWAITING_PAYMENT


def test_a_paid_order_with_a_draft_delivery_note_is_picking():
	state = order((5, 5), grand_total=120, advance_paid=120, draft=True)
	assert ship_stage(state, part_shipments=False) == PICKING


def test_a_payment_entry_for_the_rounded_total_releases_the_order():
	# Grand Total 100.40 rounds down to 100.00; a Payment Entry made from the order defaults to the 100.00 due.
	state = order((5, 5), grand_total=100.40, rounded_total=100, advance_paid=100)
	assert ship_stage(state, part_shipments=False) == READY


def test_paying_the_grand_total_short_of_the_rounded_total_still_awaits_payment():
	state = order((5, 5), grand_total=99.60, rounded_total=100, advance_paid=99.60)
	assert ship_stage(state, part_shipments=False) == AWAITING_PAYMENT


def test_an_order_whose_invoice_is_paid_in_full_is_released():
	# Make Sales Invoice first, then the payment taken on the invoice: the order's own advance stays 0.
	state = order((5, 5), grand_total=120, rounded_total=120, invoiced=120, owed=0)
	assert ship_stage(state, part_shipments=False) == READY


def test_an_order_whose_invoice_still_owes_awaits_payment():
	state = order((5, 5), grand_total=120, rounded_total=120, invoiced=120, owed=20)
	assert ship_stage(state, part_shipments=False) == AWAITING_PAYMENT


def test_a_paid_invoice_for_part_of_the_order_does_not_release_it():
	state = order((5, 5), grand_total=120, rounded_total=120, invoiced=50, owed=0)
	assert ship_stage(state, part_shipments=False) == AWAITING_PAYMENT


# The stages by point type come from the fulfillment model design (data/hubcore-fulfillment-model-design, section 3.6):
# a Partner point's work is "With partner" where a Ship point's is Ready or Picking, and every other stage is the same.
@pytest.mark.parametrize(
	("stage", "partner_stage"),
	[
		(READY, WITH_PARTNER),
		(PICKING, WITH_PARTNER),
		(AWAITING_PAYMENT, AWAITING_PAYMENT),
		(BACK_ORDERED, BACK_ORDERED),
		(ON_HOLD, ON_HOLD),
		(SHIPPED, SHIPPED),
		(NOT_IN_QUEUE, NOT_IN_QUEUE),
	],
)
def test_a_partner_point_shows_ready_and_picking_as_with_partner(stage, partner_stage):
	assert stage_for_type(stage, "Partner") == partner_stage
	assert stage_for_type(stage, "Ship") == stage


# The Pickup stages come from the fulfillment model design (section 3.6): a Pickup point has Ship's stages, plus Ready
# for pickup (the sheet is picked and packed and waits for the buyer) and Collected where Ship has Shipped.
def test_a_pickup_point_has_the_stages_the_design_lists():
	assert sorted(TYPE_STAGES["Pickup"]) == sorted(
		[
			"Awaiting payment",
			"Back ordered",
			"Ready",
			"Picking",
			"Ready for pickup",
			"On hold",
			"Collected",
		]
	)


@pytest.mark.parametrize(
	("stage", "packed", "pickup_stage"),
	[
		(PICKING, True, READY_FOR_PICKUP),
		(PICKING, False, PICKING),
		(SHIPPED, False, COLLECTED),
		(READY, False, READY),
		(BACK_ORDERED, False, BACK_ORDERED),
		(AWAITING_PAYMENT, False, AWAITING_PAYMENT),
		(ON_HOLD, False, ON_HOLD),
		(NOT_IN_QUEUE, False, NOT_IN_QUEUE),
	],
)
def test_a_pickup_point_shows_a_packed_sheet_as_ready_for_pickup_and_shipped_as_collected(
	stage, packed, pickup_stage
):
	assert stage_for_type(stage, "Pickup", packed=packed) == pickup_stage


@pytest.mark.parametrize("fulfillment_type", ["Ship", "Partner"])
def test_a_packed_sheet_is_ready_for_pickup_only_on_a_pickup_point(fulfillment_type):
	assert stage_for_type(PICKING, fulfillment_type, packed=True) != READY_FOR_PICKUP


# An order with lines on two points shows the stage of its least advanced work (docs/erp-app/fulfillment-points.md).
@pytest.mark.parametrize(
	("works", "stage"),
	[
		([READY], READY),
		([SHIPPED, BACK_ORDERED], BACK_ORDERED),
		([WITH_PARTNER, READY], READY),
		([PICKING, WITH_PARTNER], PICKING),
		([READY_FOR_PICKUP, PICKING], PICKING),
		([READY_FOR_PICKUP, COLLECTED], READY_FOR_PICKUP),
		([COLLECTED, SHIPPED], SHIPPED),
		([NOT_IN_QUEUE, SHIPPED], SHIPPED),
		([NOT_IN_QUEUE], NOT_IN_QUEUE),
		([], NOT_IN_QUEUE),
	],
)
def test_an_order_shows_the_stage_of_its_least_advanced_work(works, stage):
	assert order_stage(works) == stage
