# License: MIT
"""The custom fields of the supplier's PI, on the ERP's Supplier Quotation and its lines.

- Supplier Quotation `purchase_order`: the PO the PI is for. A quotation with it is a PI and gets the check.
- Supplier Quotation Item `po_qty`, `list_rate`, `change_pct`, `result`, `decision` and `note`: the check
  columns (`check.py`). The check writes the first four and `result`; a person writes `decision` and `note`.

The framework's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERP field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.supplier_pi.rule import DECISIONS, RESULTS

SUPPLIER_QUOTATION = "Supplier Quotation"
SUPPLIER_QUOTATION_ITEM = "Supplier Quotation Item"


def apply_custom_fields() -> None:
	"""Makes the fields of both doctypes. The check columns go after the last field the ERP declares on a line."""
	create_custom_fields(
		{
			SUPPLIER_QUOTATION: after(quotation_fields(), "supplier_name"),
			SUPPLIER_QUOTATION_ITEM: after(line_fields(), last_native_field(SUPPLIER_QUOTATION_ITEM)),
		}
	)


def quotation_fields() -> list[dict]:
	return [
		{
			"fieldname": "purchase_order",
			"fieldtype": "Link",
			"options": "Purchase Order",
			"label": "Purchase Order",
			"description": "The Purchase Order this supplier invoice is for. With it, every save checks the lines "
			"against the price list and the Purchase Order.",
		}
	]


def line_fields() -> list[dict]:
	return [
		{"fieldname": "hub_erp_pi_check_section", "fieldtype": "Section Break", "label": "PI check"},
		{
			"fieldname": "po_qty",
			"fieldtype": "Float",
			"label": "PO Qty",
			"read_only": 1,
			"description": "The quantity of this item on the Purchase Order, in this line's unit.",
		},
		{
			"fieldname": "list_rate",
			"fieldtype": "Currency",
			"options": "currency",
			"label": "List Rate",
			"read_only": 1,
			"description": "The price list's rate for this item on the invoice date. 0: the price list has none.",
		},
		{
			"fieldname": "change_pct",
			"fieldtype": "Percent",
			"label": "Change %",
			"read_only": 1,
			"in_list_view": 1,
			"description": "How far the rate is above (+) or below (-) the list rate, in percent of the list rate.",
		},
		{"fieldname": "hub_erp_pi_check_column", "fieldtype": "Column Break"},
		{
			"fieldname": "result",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(RESULTS),
			"label": "Check Result",
			"read_only": 1,
			"in_list_view": 1,
		},
		{
			"fieldname": "decision",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(DECISIONS),
			"label": "Decision",
			"in_list_view": 1,
			"description": "What to do about a line the check did not accept by itself.",
		},
		{"fieldname": "note", "fieldtype": "Small Text", "label": "PI Check Note"},
	]
