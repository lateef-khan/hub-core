# License: MIT
"""A Delivery Note made from a Sales Order by hand: the ERP's Create > Delivery Note, the Warranty Claim order's Ship
items, and a note's Get Items From > Sales Order. Each one calls the ERP's mapper `make_delivery_note` by its name, so
`override_whitelisted_methods` (hooks.py) sends them here.

An order in the ship queue ships through its pick sheet ("Print pick sheets", `actions.py`), which carries the queue's
checks: reserved stock, the fulfillment point and the part scan. A plain draft made by hand skips them and puts the
order in Picking, where a scan cannot open it, since it is no pick sheet. So for such an order the mapper is refused,
with the step to take instead. Hub Core's own code calls the mapper directly (`actions.pick_sheet`,
`shipped.new_note`), not by its name, so it is not refused. An order still gets more than one note through the queue:
a part shipment, a second fulfillment point, a later shipment.

The ship queue ships reserved stock only. With Stock Reservation off no order reaches Ready, so the mapper is the way
to ship and stays open. The ERP's bulk action in the Sales Order list, Actions > Delivery Note, calls the mapper
directly too, so it is not refused here.
"""

import frappe
from frappe import _

from hub_erp.shipping.orders import SALES_ORDER, STAGE_FIELD, draft_rows
from hub_erp.shipping.shipped import RESERVATION_FIELD, STOCK_SETTINGS
from hub_erp.shipping.stage import COLLECTED, NOT_IN_QUEUE, SHIPPED

# The flag the order's form reads to hide Ship items (`public/js/sales_order.js`).
ONLOAD_FLAG = "ships_by_pick_sheet"


@frappe.whitelist()
def make_delivery_note(source_name: str, target_doc=None, kwargs=None):
	"""Stands in for the ERP's `make_delivery_note`: refused for an order that ships through its pick sheet."""
	from erpnext.selling.doctype.sales_order.sales_order import (
		make_delivery_note as erpnext_make_delivery_note,
	)

	frappe.has_permission(SALES_ORDER, "read", doc=source_name, throw=True)
	stage = frappe.db.get_value(SALES_ORDER, source_name, STAGE_FIELD) or NOT_IN_QUEUE
	if ships_by_pick_sheet(stage, reservation_on()):
		frappe.throw(
			refusal(source_name, stage, open_notes(source_name)), title=_("Ship it from the ship queue")
		)

	return erpnext_make_delivery_note(source_name, target_doc, kwargs)


def show_flow(doc, method=None) -> None:
	"""Sales Order `onload`: tells the form whether the order ships through its pick sheet."""
	stage = doc.get(STAGE_FIELD) or NOT_IN_QUEUE
	doc.set_onload(ONLOAD_FLAG, ships_by_pick_sheet(stage, reservation_on()))


def ships_by_pick_sheet(stage: str, reservation: bool) -> bool:
	"""True when an order in `stage` ships through its pick sheet: it is in the ship queue and not done, and the
	site reserves stock."""
	return reservation and stage not in (NOT_IN_QUEUE, SHIPPED, COLLECTED)


def reservation_on() -> bool:
	return bool(frappe.db.get_single_value(STOCK_SETTINGS, RESERVATION_FIELD))


def open_notes(order: str) -> list[str]:
	"""The order's draft Delivery Notes."""
	return sorted({row.parent for row in draft_rows(order)})


def refusal(order: str, stage: str, notes: list[str]) -> str:
	"""Why a note made by hand is refused, and the step to take instead."""
	if notes:
		return _(
			"{0} is in the ship queue, so it ships through its pick sheet. Open for it now: {1}."
		).format(order, ", ".join(notes))

	return _(
		"{0} is in the ship queue ({1}), so it ships through its pick sheet: in Ready, tick it and use Actions > Print "
		"pick sheets."
	).format(order, _(stage))
