# License: MIT
"""The ship queue stage of a Sales Order, worked out from what ERPNext records. Nobody sets it by hand.

The rules, first match wins:

- not in the queue: not submitted, Closed or Cancelled, or nothing left to ship;
- On hold: ERPNext's own status On Hold (Status > Hold), which a person sets;
- Shipped: every line delivered;
- Picking: a draft Delivery Note has a line of the order, which "Print pick sheets" makes;
- Ready: every stock line still to ship is reserved (Stock Reservation Entries). With part shipments allowed, one
  reserved line is enough;
- Back ordered: the rest.

Reserved stock is held for the order: no other order can take it, and a Pick List that picks it makes the Delivery
Note fail. So an order in Ready has its stock.
"""

from hub_erp.shipping.types.order_state import OrderState

NOT_IN_QUEUE = ""
ON_HOLD = "On hold"
BACK_ORDERED = "Back ordered"
READY = "Ready"
PICKING = "Picking"
SHIPPED = "Shipped"
STAGES = (ON_HOLD, BACK_ORDERED, READY, PICKING, SHIPPED)

# Quantities are floats: a difference smaller than this is rounding, not stock.
TOLERANCE = 1e-6
# An order with no Delivery Date sorts after every dated one.
NO_DATE = "9999-12-31"


def ship_stage(order: OrderState, part_shipments: bool) -> str:
	"""The order's stage, or NOT_IN_QUEUE. `part_shipments`: a partly reserved order is Ready too."""
	if order.docstatus != 1 or order.status in ("Closed", "Cancelled"):
		return NOT_IN_QUEUE
	if order.status == "On Hold":
		return ON_HOLD
	if order.per_delivered >= 100 - TOLERANCE:
		return SHIPPED
	pending = [line for line in order.lines if line.pending_qty > TOLERANCE]
	if not pending:
		return NOT_IN_QUEUE
	if order.has_draft_delivery:
		return PICKING
	if all(line.reserved_qty >= line.pending_qty - TOLERANCE for line in pending):
		return READY
	if part_shipments and any(line.reserved_qty > TOLERANCE for line in pending):
		return READY
	return BACK_ORDERED


def queue_order(priority: bool, delivery_date, name: str) -> str:
	"""The key the queue sorts by, smallest first: priority orders, then the oldest Delivery Date, then the name.

	A list sorts by one field only, so the two are joined in one text that sorts the same way.
	"""
	return f"{0 if priority else 1} {delivery_date or NO_DATE} {name}"
