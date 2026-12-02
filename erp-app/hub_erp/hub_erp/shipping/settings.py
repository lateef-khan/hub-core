# License: MIT
"""The two ship queue choices, a company's to make: two fields in the ERP's Stock Settings, right after
"Auto Reserve Stock" (`custom_fields.py`).

- Partly reserved orders: "Ship whole orders only" (Ready needs every stock line reserved) or "Allow part
  shipments" (a partly reserved order is Ready too, and its pick sheet carries the reserved quantity).
- Reserve stock after a restock: "Fill whole orders first" (skip an order the free stock cannot fully cover) or
  "Spread in queue order" (each order in turn takes what it can).

A blank field reads as the first choice of each.
"""

import frappe

STOCK_SETTINGS = "Stock Settings"
PART_SHIPMENTS_FIELD = "ship_queue_partly_reserved"
RESTOCK_FIELD = "ship_queue_restock_reserve"

WHOLE_ORDERS_ONLY = "Ship whole orders only"
ALLOW_PART_SHIPMENTS = "Allow part shipments"
FILL_WHOLE_ORDERS = "Fill whole orders first"
SPREAD_IN_QUEUE_ORDER = "Spread in queue order"


def part_shipments_allowed() -> bool:
	"""True when a partly reserved order is Ready."""
	return _read(PART_SHIPMENTS_FIELD) == ALLOW_PART_SHIPMENTS


def fill_whole_orders_first() -> bool:
	"""True when "Reserve stock" skips an order it cannot fill."""
	return _read(RESTOCK_FIELD) != SPREAD_IN_QUEUE_ORDER


def _read(field: str) -> str | None:
	return frappe.db.get_single_value(STOCK_SETTINGS, field)


def on_stock_settings_update(doc, method=None) -> None:
	"""Stock Settings `on_update`: a new rule for partly reserved orders moves orders between Ready and Back ordered,
	so every open order gets its stage again, in the background."""
	before = doc.get_doc_before_save()
	if before is not None and before.get(PART_SHIPMENTS_FIELD) == doc.get(PART_SHIPMENTS_FIELD):
		return
	frappe.enqueue("hub_erp.shipping.orders.refresh_open_orders", queue="long", enqueue_after_commit=True)
