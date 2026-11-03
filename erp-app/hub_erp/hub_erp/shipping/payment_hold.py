# License: MIT
"""Holds shipping until the customer pays: the Delivery Note `validate` hook refuses a note with a line of a Sales
Order that is Awaiting payment (`stage.awaiting_payment`).

`validate` runs on every save and on submit, so it covers every way a note is made: "Print pick sheets", the Sales
Order's "Ship items" button and ERPNext's own Create > Delivery Note. A return brings stock back, so it is not held.
"""

import frappe
from frappe import _

from hub_erp.shipping.orders import SALES_ORDER, STATE_FIELDS, order_state
from hub_erp.shipping.stage import awaiting_payment


def check_paid(doc, method=None) -> None:
	"""Delivery Note `validate`: refuses a note for an order the customer must pay first and has not paid."""
	if doc.get("is_return"):
		return

	names = dict.fromkeys(row.against_sales_order for row in doc.items if row.get("against_sales_order"))
	unpaid = [name for name in names if is_unpaid(name)]
	if not unpaid:
		return

	frappe.throw(
		_("The customer must pay before {0} ships. Send the pay link or enter the payment first.").format(
			", ".join(unpaid)
		),
		title=_("Awaiting payment"),
	)


def is_unpaid(name: str) -> bool:
	order = frappe.db.get_value(SALES_ORDER, name, STATE_FIELDS, as_dict=True)
	return bool(order) and awaiting_payment(order_state(name, order))
