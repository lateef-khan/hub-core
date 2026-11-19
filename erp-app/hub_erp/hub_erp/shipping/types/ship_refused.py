# License: MIT


class ShipRefused(Exception):
	"""Raised by the shipped step (`shipped.py`) when it will not record a Shipment; nothing was written. Its `code`
	says why (the codes below, docs/erp-app/fulfillment-points.md), so a caller can answer its partner or put a Comment on the
	order; its message says it for a person."""

	NOT_FOUND = "not_found"
	NOT_SUBMITTED = "not_submitted"
	ON_HOLD = "on_hold"
	CLOSED = "closed"
	FULLY_SHIPPED = "fully_shipped"
	NOT_ON_ORDER = "not_on_order"
	MORE_THAN_LEFT = "more_than_left"
	SEVERAL_NOTES = "several_notes"
	NO_OPEN_NOTE = "no_open_note"

	def __init__(self, code: str, message: str):
		super().__init__(message)
		self.code = code
