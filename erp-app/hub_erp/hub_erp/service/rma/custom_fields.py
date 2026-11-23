# License: MIT
"""The custom fields of the RMA side, made on every install and migrate with the other service fields.

- Warranty Claim `rma`: the RMA a repair claim was made for.
- Shipment `rma`: the RMA a parcel belongs to, in either direction.
- Purchase Receipt `supplier_rma_no`: the supplier's own number for a return to them.
- Support Settings `rma_receipt_stock_entry_type`: the Stock Entry Type that takes a replaced unit in.
- Delivery Note and Sales Invoice `rma`: the RMA a return was made for, set when the return is built, so a hook of the
  company can read it before the return is saved.
- Sales Order Item `rma_item`: the RMA line a replacement line replaces, so the order checks that the old unit is covered
  when the line is free (`warranty_gate.check_order`). It is copied like `given_under_warranty`, so an amended order
  keeps it.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

WARRANTY_CLAIM = "Warranty Claim"
SHIPMENT = "Shipment"
PURCHASE_RECEIPT = "Purchase Receipt"
SUPPORT_SETTINGS = "Support Settings"
SALES_ORDER_ITEM = "Sales Order Item"
DELIVERY_NOTE = "Delivery Note"
SALES_INVOICE = "Sales Invoice"


def apply_rma_custom_fields() -> None:
	create_custom_fields(
		{
			WARRANTY_CLAIM: after(claim_fields(), "sales_order"),
			SHIPMENT: after(shipment_fields(), "shipment_delivery_note"),
			PURCHASE_RECEIPT: after(purchase_receipt_fields(), "supplier_delivery_note"),
			SUPPORT_SETTINGS: after(support_settings_fields(), "warranty_starts_on"),
			SALES_ORDER_ITEM: after(sales_order_item_fields(), "item_name"),
			DELIVERY_NOTE: after(return_fields(), "return_against"),
			SALES_INVOICE: after(return_fields(), "return_against"),
		}
	)


def claim_fields() -> list[dict]:
	return [
		{
			"fieldname": "rma",
			"fieldtype": "Link",
			"options": "RMA",
			"label": "RMA",
			"no_copy": 1,
			"search_index": 1,
			"description": "The return this repair claim was made for.",
		}
	]


def return_fields() -> list[dict]:
	return [
		{
			"fieldname": "rma",
			"fieldtype": "Link",
			"options": "RMA",
			"label": "RMA",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "eval:doc.rma",
			"search_index": 1,
			"description": "The RMA this return was made for.",
		}
	]


def sales_order_item_fields() -> list[dict]:
	return [
		{
			"fieldname": "rma_item",
			"fieldtype": "Data",
			"label": "RMA Item",
			"read_only": 1,
			"hidden": 1,
			"description": "The RMA line this replacement line replaces.",
		}
	]


def shipment_fields() -> list[dict]:
	return [
		{
			"fieldname": "rma",
			"fieldtype": "Link",
			"options": "RMA",
			"label": "RMA",
			"no_copy": 1,
			"description": "The return this parcel belongs to, on its way in or back.",
		}
	]


def purchase_receipt_fields() -> list[dict]:
	return [
		{
			"fieldname": "supplier_rma_no",
			"fieldtype": "Data",
			"label": "Supplier RMA No",
			"depends_on": "eval:doc.is_return",
			"no_copy": 1,
			"description": "The supplier's own number for this return.",
		}
	]


def support_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "rma_receipt_stock_entry_type",
			"fieldtype": "Link",
			"options": "Stock Entry Type",
			"label": "RMA Receipt Stock Entry Type",
			"description": "The Stock Entry Type that takes a replaced unit into stock. Empty: Material Receipt.",
		}
	]
