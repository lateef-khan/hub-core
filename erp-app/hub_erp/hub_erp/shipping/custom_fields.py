# License: MIT
"""The custom fields of the ship queue.

- Sales Order `set_fulfillment_point`: the order's default point, which fills each line that has none
  (`fulfillment_points.py`). `ship_priority`: a person's call, the order goes first in its stage. `ship_stage`: the
  stage of its least advanced work, read only, worked out by `orders.py` (`stage.py` has the rules).
  `ship_queue_order`: the hidden key the queue sorts by. `last_shipped_on`: the posting date of the latest submitted
  Delivery Note.
- Sales Order Item `fulfillment_point`: the point that ships the line. `fulfillment_stage` and
  `fulfillment_shipped_on`: the stage and the last ship date of the line's work (the order's lines on its point),
  read only. A point's tabs filter on them (`layouts.py`); the "Shipped (7 days)" tab counts from
  `fulfillment_shipped_on`. No line field has the name of an order field, because the framework's list puts a filter into the order's filter box of the same
  name, even a filter on a line.
- Shipping Rule `fulfillment_point`: the point its orders propose for a line that has none (`fulfillment_points.py`): the
  link from the delivery method the buyer chose to the work that serves it.
- Delivery Note `fulfillment_point`, `partner_status` and `partner_backorder_of`: set only on a partner send, the draft
  note a Partner point's work goes to its partner in (`partner_send.py`): its point, where it stands, and for the rest
  of a part ship, the note whose reference it keeps. A cancelled send is the discarded note and a shipped one the
  submitted note, so neither is a status.
- Delivery Note `ship_queue_hand_over`: set on the draft notes of a Pickup point's work, which wait for Hand over: the
  pack flow's auto finish leaves them (`actions.py`, `finish.py`).
- Delivery Note `ship_queue_scan`: set on the draft notes "Print pick sheets" makes, so only they have the scan check.
  `ship_queue_scan_part`: the box a part's package is scanned (or its part number typed) into.
  `ship_queue_scan_tracking`: the box the carrier label's tracking barcode (or the "No tracking" code) is scanned into;
  it fills the ERP's own Transport Receipt No, which stays where the ERP has it.
  `ship_queue_prompt_qty`: the ERP's "Prompt Qty" for this scan box, as Pick List has. Delivery Note Item
  `scanned_qty`: how many stock units of the line are scanned (`scan.py`). `ship_queue_short`: the Short button on
  the line (`short.py`).
- Pick List `ship_queue_scan_part`: the same Scan Part box, on a draft Pick List for a delivery in the ERP's Scan Mode.
  The scan counts into the ERP's own Picked Qty; the ERP's own Scan Barcode box is hidden there by the form script
  (`public/js/pick_list_scan.js`), not by a change to its field. `ship_queue_scan_tracking`, `ship_queue_transporter`
  and `ship_queue_tracking_no`: the Scan Tracking box, the carrier and the tracking number, which a Pick List has no
  field for. They are kept on the list until its finish makes the Delivery Note and puts them on it (`finish.py`).
- Stock Settings `ship_queue_partly_reserved` and `ship_queue_restock_reserve`: the company's two choices
  (`settings.py`), right after "Auto Reserve Stock" in the Stock Reservation tab.
- Tracking Service `service`: its list is the tracking providers the installed apps list (`tracking/registry.py`),
  written as a Property Setter only when it differs.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERP field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.shared.provider_list import set_provider_list
from hub_erp.shipping.fulfillment_points import FULFILLMENT_POINT, ORDER_POINT_FIELD, POINT_FIELD
from hub_erp.shipping.orders import (
	HAND_OVER_FIELD,
	LINE_SHIPPED_ON_FIELD,
	LINE_STAGE_FIELD,
	SALES_ORDER,
	SALES_ORDER_ITEM,
)
from hub_erp.shipping.partner_send import (
	BACKORDER_FIELD,
	NOTE_POINT_FIELD,
	PARTNER_STATUS_FIELD,
)
from hub_erp.shipping.partner_send import STATUSES as PARTNER_STATUSES
from hub_erp.shipping.scan import (
	DELIVERY_NOTE,
	DELIVERY_NOTE_ITEM,
	PICK_LIST,
	PROMPT_QTY_FIELD,
	SCAN_FLAG,
	SCAN_PART_FIELD,
	SCAN_TRACKING_FIELD,
	SCANNED_FIELD,
	TRACKING_FIELDS,
	TRANSPORTER_FIELDS,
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
from hub_erp.shipping.short import SHORT_FIELD
from hub_erp.shipping.stage import STAGES
from hub_erp.shipping.tracking.registry import provider_names as tracking_provider_names

# A Pick List is in the pack flow while it is a draft for a delivery with the ERP's Scan Mode on.
IN_FLOW = "eval:doc.docstatus==0 && doc.purpose=='Delivery' && doc.scan_mode"


def apply_custom_fields() -> None:
	create_custom_fields(
		{
			SALES_ORDER: after(sales_order_fields(), "delivery_date"),
			SALES_ORDER_ITEM: after(sales_order_item_fields(), "warehouse"),
			SHIPPING_RULE: after(shipping_rule_fields(), "label"),
			DELIVERY_NOTE: after(delivery_note_fields(), "scan_barcode"),
			DELIVERY_NOTE_ITEM: after(delivery_note_item_fields(), "qty"),
			PICK_LIST: after(pick_list_fields(), "scan_barcode"),
			STOCK_SETTINGS: after(stock_settings_fields(), "auto_reserve_stock"),
		}
	)

	set_provider_list("Tracking Service", "service", tracking_provider_names())


SHIPPING_RULE = "Shipping Rule"

# Only a point that is not disabled can be picked for a line.
OPEN_POINTS = '[["Fulfillment Point","disabled","=",0]]'


def sales_order_fields() -> list[dict]:
	return [
		{
			"fieldname": ORDER_POINT_FIELD,
			"fieldtype": "Link",
			"options": FULFILLMENT_POINT,
			"label": "Set Fulfillment Point",
			"link_filters": OPEN_POINTS,
			"allow_on_submit": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": "Ships the lines that have no point of their own. Changing it moves every line to it.",
		},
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


def shipping_rule_fields() -> list[dict]:
	return [
		{
			"fieldname": POINT_FIELD,
			"fieldtype": "Link",
			"options": FULFILLMENT_POINT,
			"label": "Fulfillment Point",
			"link_filters": OPEN_POINTS,
			"description": "The point that serves orders with this rule: it is proposed for each line that has no "
			"point of its own and no Set Fulfillment Point. Empty: the default point.",
		},
	]


def sales_order_item_fields() -> list[dict]:
	return [
		{
			"fieldname": POINT_FIELD,
			"fieldtype": "Link",
			"options": FULFILLMENT_POINT,
			"label": "Fulfillment Point",
			"link_filters": OPEN_POINTS,
			"allow_on_submit": 1,
			"search_index": 1,
			"description": "Who ships this line, and so which queue it is in. Empty: the order's point.",
		},
		{
			"fieldname": LINE_STAGE_FIELD,
			"fieldtype": "Select",
			"label": "Fulfillment Stage",
			"options": "\n" + "\n".join(STAGES),
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
			"search_index": 1,
			"description": "The stage of this order's lines on the line's point.",
		},
		{
			"fieldname": LINE_SHIPPED_ON_FIELD,
			"fieldtype": "Date",
			"label": "Fulfillment Shipped On",
			"hidden": 1,
			"read_only": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
		},
	]


def delivery_note_fields() -> list[dict]:
	return [
		{
			"fieldname": NOTE_POINT_FIELD,
			"fieldtype": "Link",
			"options": FULFILLMENT_POINT,
			"label": "Partner Fulfillment Point",
			"read_only": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"search_index": 1,
			"description": "Set on a partner send: the Partner point whose partner ships this note.",
		},
		{
			"fieldname": PARTNER_STATUS_FIELD,
			"fieldtype": "Select",
			"label": "Partner Status",
			"options": "\n" + "\n".join(PARTNER_STATUSES),
			"read_only": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"depends_on": f"eval:doc.{NOTE_POINT_FIELD}",
			"description": "Where the partner send stands. The Partner menu sends it again or cancels it. A cancelled "
			"send is the discarded note; a shipped one is the submitted note.",
		},
		{
			"fieldname": BACKORDER_FIELD,
			"fieldtype": "Link",
			"options": DELIVERY_NOTE,
			"label": "Rest Of Partner Send",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": f"eval:doc.{BACKORDER_FIELD}",
			"description": "The partner shipped part of that note: this note is the rest, under its reference.",
		},
		{
			"fieldname": HAND_OVER_FIELD,
			"fieldtype": "Check",
			"label": "Waits For Hand Over",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": "Set on a Pickup point's pick sheet: it is submitted by Hand over, when the buyer collects "
			"the goods, not by the scan finish.",
		},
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
			"fieldname": SCAN_TRACKING_FIELD,
			"fieldtype": "Data",
			"options": "Barcode",
			"label": "Scan Tracking",
			"depends_on": f"eval:doc.docstatus==0 && doc.{SCAN_FLAG} && !doc.{HAND_OVER_FIELD}",
			"no_copy": 1,
			"print_hide": 1,
			"description": "Scan the carrier label's tracking barcode, or the No tracking code.",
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
			"depends_on": IN_FLOW,
			"no_copy": 1,
			"print_hide": 1,
			"description": "Scan a part's package, or type its part number and press Enter.",
		},
		{
			"fieldname": SCAN_TRACKING_FIELD,
			"fieldtype": "Data",
			"options": "Barcode",
			"label": "Scan Tracking",
			"depends_on": IN_FLOW,
			"no_copy": 1,
			"print_hide": 1,
			"description": "Scan the carrier label's tracking barcode, or the No tracking code.",
		},
		{
			"fieldname": TRANSPORTER_FIELDS[PICK_LIST],
			"fieldtype": "Link",
			"options": "Supplier",
			"label": "Transporter",
			"link_filters": '[["Supplier","is_transporter","=",1]]',
			"depends_on": IN_FLOW,
			"no_copy": 1,
			"print_hide": 1,
			"description": "The carrier. It goes on the Delivery Note this list makes.",
		},
		{
			"fieldname": TRACKING_FIELDS[PICK_LIST],
			"fieldtype": "Data",
			"label": "Tracking Number",
			"read_only": 1,
			"depends_on": f"eval:doc.docstatus==0 && doc.{TRACKING_FIELDS[PICK_LIST]}",
			"no_copy": 1,
			"print_hide": 1,
			"description": "Written by the Scan Tracking box. It goes on the Delivery Note this list makes, as its "
			"Transport Receipt No.",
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
