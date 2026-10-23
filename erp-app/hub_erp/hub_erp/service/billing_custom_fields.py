# License: MIT
"""The custom fields of parts and billing, made on every install and migrate with the other service fields.

- Support Settings, section "Warranty and Service": `defective_parts_warehouse` (where a removed part is put),
  `removed_parts_stock_entry_type` (empty: Material Receipt), `scrap_parts_stock_entry_type` (empty: Material Issue),
  `labor_item` (the service Item of a labor line).
- Quotation, Sales Order, Sales Invoice `warranty_claim`: the Warranty Claim the document bills. ERPNext's mapper
  copies it from a Quotation to its Sales Order and from a Sales Order to its Sales Invoice.
- Quotation Item, Sales Order Item, Delivery Note Item, Sales Invoice Item `warranty_claim_part` (the part row of
  the claim the line came from) and `given_under_warranty` (the line is free under the warranty). They copy down
  the same chain.
- Warranty Claim `billing_summary`: the line under the parts that shows what the claim costs and bills.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

SUPPORT_SETTINGS = "Support Settings"
WARRANTY_CLAIM = "Warranty Claim"
SELLING_DOCUMENTS = ("Quotation", "Sales Order", "Sales Invoice")
SELLING_ITEMS = ("Quotation Item", "Sales Order Item", "Delivery Note Item", "Sales Invoice Item")


def apply_billing_custom_fields() -> None:
	"""Makes the fields of every doctype. Each follows an ERPNext field (the Support Settings ones, the field the RMA
	side put there)."""
	fields = {
		SUPPORT_SETTINGS: after(support_settings_fields(), "rma_receipt_stock_entry_type"),
		WARRANTY_CLAIM: after(claim_fields(), "parts"),
	}
	for doctype in SELLING_DOCUMENTS:
		fields[doctype] = after(document_fields(), "customer_name")
	for doctype in SELLING_ITEMS:
		fields[doctype] = after(item_fields(), "item_name")
	create_custom_fields(fields)


def support_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "defective_parts_warehouse",
			"fieldtype": "Link",
			"options": "Warehouse",
			"label": "Defective Parts Warehouse",
			"description": 'Where "Receive removed parts" on a Warranty Claim puts a faulty part, when its row names no '
			"warehouse.",
		},
		{
			"fieldname": "removed_parts_stock_entry_type",
			"fieldtype": "Link",
			"options": "Stock Entry Type",
			"label": "Removed Parts Stock Entry Type",
			"description": "The Stock Entry Type that takes a removed part into stock. Empty: Material Receipt.",
		},
		{
			"fieldname": "scrap_parts_stock_entry_type",
			"fieldtype": "Link",
			"options": "Stock Entry Type",
			"label": "Scrap Parts Stock Entry Type",
			"description": 'The Stock Entry Type of "Scrap removed parts", which takes a faulty part out of stock. Empty: '
			"Material Issue.",
		},
		{
			"fieldname": "labor_item",
			"fieldtype": "Link",
			"options": "Item",
			"label": "Labor Item",
			"link_filters": '[["Item", "is_stock_item", "=", 0]]',
			"description": 'The service Item of the labor line that "Make Sales Invoice" on a Warranty Claim adds with the '
			"billable timesheets of its visits.",
		},
	]


def document_fields() -> list[dict]:
	return [
		{
			"fieldname": "warranty_claim",
			"fieldtype": "Link",
			"options": "Warranty Claim",
			"label": "Warranty Claim",
			"read_only": 1,
			"search_index": 1,
			"description": "The Warranty Claim this document bills. Made by the claim's buttons.",
		}
	]


def item_fields() -> list[dict]:
	return [
		{
			"fieldname": "warranty_claim_part",
			"fieldtype": "Data",
			"label": "Warranty Claim Part",
			"read_only": 1,
			"hidden": 1,
			"search_index": 1,
			"description": "The part row of the Warranty Claim this line came from.",
		},
		{
			"fieldname": "given_under_warranty",
			"fieldtype": "Check",
			"label": "Given Under Warranty",
			"read_only": 1,
			"description": "A free line under the warranty. When its rate is 0, the cost goes to the Company's "
			"Warranty Expense Account on the Delivery Note and the Sales Invoice.",
		},
	]


def claim_fields() -> list[dict]:
	return [
		{
			"fieldname": "billing_summary",
			"fieldtype": "HTML",
			"label": "Billing Summary",
		}
	]
