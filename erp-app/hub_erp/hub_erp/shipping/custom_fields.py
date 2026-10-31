# License: MIT
"""The custom fields of the ship queue.

- Sales Order `ship_priority`: a person's call, the order goes first in its stage. `ship_stage`: the stage, read only,
  worked out by `orders.py` (`stage.py` has the rules). `ship_queue_order`: the hidden key the queue sorts by.
  `last_shipped_on`: the posting date of the latest submitted Delivery Note; the "Shipped (7 days)" tab counts from it.
- Stock Settings `ship_queue_partly_reserved` and `ship_queue_restock_reserve`: the company's two choices
  (`settings.py`), right after "Auto Reserve Stock" in the Stock Reservation tab.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.shipping.orders import SALES_ORDER
from hub_erp.shipping.settings import (
	ALLOW_PART_SHIPMENTS,
	FILL_WHOLE_ORDERS,
	PART_SHIPMENTS_FIELD,
	RESTOCK_FIELD,
	SPREAD_IN_QUEUE_ORDER,
	STOCK_SETTINGS,
	WHOLE_ORDERS_ONLY,
)
from hub_erp.shipping.stage import STAGES


def apply_custom_fields() -> None:
	create_custom_fields(
		{
			SALES_ORDER: after(sales_order_fields(), "delivery_date"),
			STOCK_SETTINGS: after(stock_settings_fields(), "auto_reserve_stock"),
		}
	)


def sales_order_fields() -> list[dict]:
	return [
		{
			"fieldname": "ship_priority",
			"fieldtype": "Check",
			"label": "Ship Priority",
			"allow_on_submit": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"description": "Goes first in its stage of the ship queue.",
		},
		{
			"fieldname": "ship_stage",
			"fieldtype": "Select",
			"label": "Ship Stage",
			"options": "\n" + "\n".join(STAGES),
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"search_index": 1,
			"description": "Worked out from the order's reserved stock, its Delivery Notes and its status.",
		},
		{
			"fieldname": "last_shipped_on",
			"fieldtype": "Date",
			"label": "Last Shipped On",
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
			"description": "The posting date of the order's latest submitted Delivery Note.",
		},
		{
			"fieldname": "ship_queue_order",
			"fieldtype": "Data",
			"label": "Ship Queue Order",
			"hidden": 1,
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
	]


def stock_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": PART_SHIPMENTS_FIELD,
			"fieldtype": "Select",
			"label": "Ship Queue: Partly Reserved Orders",
			"options": f"{WHOLE_ORDERS_ONLY}\n{ALLOW_PART_SHIPMENTS}",
			"default": WHOLE_ORDERS_ONLY,
			"depends_on": "eval:doc.enable_stock_reservation",
			"description": "Ship whole orders only: an order is Ready when all its stock is reserved. "
			"Allow part shipments: an order with some stock reserved is Ready too, and its pick sheet "
			"carries what is reserved.",
		},
		{
			"fieldname": RESTOCK_FIELD,
			"fieldtype": "Select",
			"label": "Ship Queue: Reserve Stock After a Restock",
			"options": f"{FILL_WHOLE_ORDERS}\n{SPREAD_IN_QUEUE_ORDER}",
			"default": FILL_WHOLE_ORDERS,
			"depends_on": "eval:doc.enable_stock_reservation",
			"description": 'What "Reserve stock" on back ordered orders does. Fill whole orders first: it skips '
			"an order the free stock cannot fully cover. Spread in queue order: each order in turn takes what "
			"it can.",
		},
	]
