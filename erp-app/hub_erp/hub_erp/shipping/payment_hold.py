# License: MIT
"""Holds shipping until the customer pays: the Delivery Note and Sales Invoice `validate` hook refuses a document
that ships (`billing.ships`: a Delivery Note, or a Sales Invoice with Update Stock, not a return) with a line of a
Sales Order that is Awaiting payment (`stage.awaiting_payment`).

`validate` runs on every save and on submit, so it covers every way a note is made: "Print pick sheets", the Sales
Order's "Ship items" button and the ERP's own Create > Delivery Note, and an invoice made from the order with Update
Stock ticked. A return brings stock back, so it is not held. A Delivery Note line links its order through
`against_sales_order`, a Sales Invoice line through `sales_order`.
"""

import frappe
from frappe import _

from hub_erp.service.billing import ships
from hub_erp.shipping.orders import SALES_ORDER, STATE_FIELDS, order_state
from hub_erp.shipping.stage import awaiting_payment


def check_paid(doc, method=None) -> None:
	"""Delivery Note and Sales Invoice `validate`: refuses a shipment for an order the customer must pay first and has
	not paid."""
	if not ships(doc):
		return

	field = "against_sales_order" if doc.doctype == "Delivery Note" else "sales_order"
	names = dict.fromkeys(row.get(field) for row in doc.items if row.get(field))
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
