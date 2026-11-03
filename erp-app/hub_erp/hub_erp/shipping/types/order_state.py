# License: MIT

from dataclasses import dataclass

from hub_erp.shipping.types.order_line import OrderLine


@dataclass(frozen=True)
class OrderState:
	"""What the ship queue reads from a Sales Order to give it a stage."""

	docstatus: int
	status: str
	per_delivered: float
	# A draft Delivery Note has a line of this order: someone is picking it.
	has_draft_delivery: bool
	lines: tuple[OrderLine, ...]
	grand_total: float
	# What the customer pays: the Grand Total rounded, or 0 when rounding is off.
	rounded_total: float
	# The order has a Payment Terms Template: a credit-terms customer ships first and pays the invoice.
	has_payment_terms: bool
	# ERPNext's Advance Payment Status; "Fully Paid" once its Payment Requests are all paid.
	advance_payment_status: str
	# What the customer has paid in advance (Payment Entries against the order), Payment Request or not.
	advance_paid: float
	# The order's submitted Sales Invoices, returns left out: what they bill (Rounded Total, else Grand Total) and what
	# is still owed on them.
	invoiced_total: float
	invoiced_outstanding: float
