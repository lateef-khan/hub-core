# License: MIT
"""The custom fields of the ship queue.

- Sales Order `ship_priority`: a person's call, the order goes first in its stage. `ship_stage`: the stage, read only,
  worked out by `orders.py` (`stage.py` has the rules). `ship_queue_order`: the hidden key the queue sorts by.
  `last_shipped_on`: the posting date of the latest submitted Delivery Note; the "Shipped (7 days)" tab counts from it.
- Delivery Note `ship_queue_scan`: set on the draft notes "Print pick sheets" makes, so only they have the scan check.
  `ship_queue_scan_part`: the box a part's package is scanned (or its part number typed) into.
  `ship_queue_prompt_qty`: ERPNext's "Prompt Qty" for this scan box, as Pick List has. Delivery Note Item
  `scanned_qty`: how many stock units of the line are scanned (`scan.py`). `ship_queue_short`: the Short button on
  the line (`short.py`).
- Stock Entry `ship_queue_short_issue`: set on the draft Material Issue the Short button makes (`short.py`), so
  "Reserve stock" counts its units as not there until it is submitted or deleted.
- Pick List `ship_queue_scan_part`: the same Scan Part box, on a draft Pick List for a delivery in ERPNext's Scan Mode.
  The scan counts into ERPNext's own Picked Qty; ERPNext's own Scan Barcode box is hidden there by the form script
  (`public/js/pick_list_scan.js`), not by a change to its field.
- Stock Settings `ship_queue_partly_reserved` and `ship_queue_restock_reserve`: the company's two choices
  (`settings.py`), right after "Auto Reserve Stock" in the Stock Reservation tab.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.shipping.orders import SALES_ORDER
from hub_erp.shipping.scan import (
	DELIVERY_NOTE,
	DELIVERY_NOTE_ITEM,
	PICK_LIST,
	PROMPT_QTY_FIELD,
	SCAN_FLAG,
	SCAN_PART_FIELD,
	SCANNED_FIELD,
)
from hub_erp.shipping.settings import (
	ALLOW_PART_SHIPMENTS,
	FILL_WHOLE_ORDERS,
	PART_SHIPMENTS_FIELD,
	RESTOCK_FIELD,
	SPREAD_IN_QUEUE_ORDER,
	STOCK_SETTINGS,
	WHOLE_ORDERS_ONLY,
)
from hub_erp.shipping.short import SHORT_FIELD, SHORT_ISSUE_FIELD, STOCK_ENTRY
from hub_erp.shipping.stage import STAGES


def apply_custom_fields() -> None:
	create_custom_fields(
		{
			SALES_ORDER: after(sales_order_fields(), "delivery_date"),
			DELIVERY_NOTE: after(delivery_note_fields(), "scan_barcode"),
			DELIVERY_NOTE_ITEM: after(delivery_note_item_fields(), "qty"),
			PICK_LIST: after(pick_list_fields(), "scan_barcode"),
			STOCK_ENTRY: after(stock_entry_fields(), "stock_entry_type"),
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


def delivery_note_fields() -> list[dict]:
	return [
		{
			"fieldname": SCAN_FLAG,
			"fieldtype": "Check",
			"label": "Scan Check",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": 'Set on a draft made by "Print pick sheets": it cannot be submitted until every stock line is scanned.',
		},
		{
			"fieldname": SCAN_PART_FIELD,
			"fieldtype": "Data",
			"options": "Barcode",
			"label": "Scan Part",
			"depends_on": f"eval:doc.docstatus==0 && doc.{SCAN_FLAG}",
			"no_copy": 1,
			"print_hide": 1,
			"description": "Scan a part's package, or type its part number and press Enter.",
		},
		{
			"fieldname": PROMPT_QTY_FIELD,
			"fieldtype": "Check",
			"label": "Prompt Qty",
			"depends_on": f"eval:doc.docstatus==0 && doc.{SCAN_FLAG}",
			"no_copy": 1,
			"print_hide": 1,
			"description": "Ask how many after each scan, instead of counting one.",
		},
	]


def pick_list_fields() -> list[dict]:
	return [
		{
			"fieldname": SCAN_PART_FIELD,
			"fieldtype": "Data",
			"options": "Barcode",
			"label": "Scan Part",
			"depends_on": "eval:doc.docstatus==0 && doc.purpose=='Delivery' && doc.scan_mode",
			"no_copy": 1,
			"print_hide": 1,
			"description": "Scan a part's package, or type its part number and press Enter.",
		},
	]


def delivery_note_item_fields() -> list[dict]:
	return [
		{
			"fieldname": SCANNED_FIELD,
			"fieldtype": "Float",
			"label": "Scanned Qty (Stock UOM)",
			"in_list_view": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
		},
		{
			"fieldname": SHORT_FIELD,
			"fieldtype": "Button",
			"label": "Short",
			"in_list_view": 1,
			"print_hide": 1,
		},
	]


def stock_entry_fields() -> list[dict]:
	return [
		{
			"fieldname": SHORT_ISSUE_FIELD,
			"fieldtype": "Check",
			"label": "Made by Short",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": "Set on the draft Material Issue a pick sheet's Short button makes: its units are not "
			"reserved while it is a draft.",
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
