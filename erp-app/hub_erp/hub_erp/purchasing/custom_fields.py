# License: MIT
"""The custom fields of purchasing: the order cycle on Supplier Group, the purchasing section on Buying
Settings, the read-only usage section on Item that the usage job fills, the PO email mark on Contact, and
the sent stamp on Purchase Order.

- Contact `purchase_order_email` (blank, To or CC): who "Send to supplier" mails (recipients.py).
- Purchase Order `sent_to_supplier_on` and `sent_to_supplier_by`: set by "Send to supplier"
  (send_to_supplier.py). A draft PO that has them is "Sent"; one that has not is "Draft".
- Buying Settings `po_excel_template`: the Excel layout "Send to supplier" fills.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
The order cycle section goes after the last field ERPNext itself declares, so a field another app adds is
not pushed around. The other two sections go after a named field instead: Item's last field opens its
Connections tab, and Buying Settings' last field sits on its Document Naming tab, where a buyer does not look.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.order_cycle import WEEKDAYS
from hub_erp.purchasing.settings import (
	DEFAULT_COVER_DAYS,
	DEFAULT_REORDER_MODE,
	DEFAULT_SAFETY_DAYS,
	DEFAULT_USAGE_DAYS,
	REORDER_MODE_TYPED,
	REORDER_MODE_USAGE,
)

SUPPLIER_GROUP = "Supplier Group"
BUYING_SETTINGS = "Buying Settings"
ITEM = "Item"
# The last field of Item's "Auto re-order" section, in its Inventory tab: the usage goes beside the reorder rules.
ITEM_ANCHOR = "reorder_levels"
# The last field of Buying Settings' first tab, Defaults: the purchasing settings are there when a buyer opens the page.
BUYING_SETTINGS_ANCHOR = "supplier_group"
CONTACT = "Contact"
PURCHASE_ORDER = "Purchase Order"
BLANK_TEMPLATE_URL = "/assets/hub_erp/files/po_excel_blank.xlsx"


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each section follows an ERPNext field."""
	create_custom_fields(
		{
			SUPPLIER_GROUP: after(supplier_group_fields(), last_native_field(SUPPLIER_GROUP)),
			BUYING_SETTINGS: after(buying_settings_fields(), BUYING_SETTINGS_ANCHOR),
			ITEM: after(item_fields(), ITEM_ANCHOR),
			CONTACT: after(contact_fields(), "email_id"),
			PURCHASE_ORDER: after(purchase_order_fields(), "order_confirmation_date"),
		}
	)


def after(fields: list[dict], fieldname: str) -> list[dict]:
	"""`fields` in a chain, the first after `fieldname` and each next one after the one before."""
	chained = []
	for field in fields:
		chained.append({**field, "insert_after": fieldname})
		fieldname = field["fieldname"]
	return chained


def last_native_field(doctype: str) -> str:
	"""The fieldname of the last field the doctype's own definition declares, custom fields left out."""
	custom = set(frappe.get_all("Custom Field", filters={"dt": doctype}, pluck="fieldname"))
	return next(
		df.fieldname for df in reversed(frappe.get_meta(doctype).fields) if df.fieldname not in custom
	)


def supplier_group_fields() -> list[dict]:
	return [
		{"fieldname": "hub_erp_order_cycle_section", "fieldtype": "Section Break", "label": "Order cycle"},
		{
			"fieldname": "order_every_weeks",
			"fieldtype": "Int",
			"label": "Order Every (Weeks)",
			"description": "1 = every week, 2 = every other week, and so on. Empty or 0: this group has no order cycle.",
		},
		{
			"fieldname": "order_weekday",
			"fieldtype": "Select",
			"label": "Order Weekday",
			"options": "\n" + "\n".join(WEEKDAYS),
			"mandatory_depends_on": "eval:doc.order_every_weeks > 0",
			"description": "The day of the week the group is ordered on.",
		},
		{
			"fieldname": "order_start_date",
			"fieldtype": "Date",
			"label": "Order Start Date",
			"mandatory_depends_on": "eval:doc.order_every_weeks > 0",
			"description": "The count of weeks starts on the first order weekday on or after this date.",
		},
		{
			"fieldname": "last_order_date",
			"fieldtype": "Date",
			"label": "Last Order Date",
			"read_only": 1,
			"description": "Set when the draft purchase orders for the group are made, by the daily job or by Make drafts now.",
		},
		{
			"fieldname": "next_order_date",
			"fieldtype": "Date",
			"label": "Next Order Date",
			"read_only": 1,
			"description": "Worked out from the cycle on every save. Empty when the cycle is not complete.",
		},
	]


def buying_settings_fields() -> list[dict]:
	return [
		{"fieldname": "hub_erp_purchasing_section", "fieldtype": "Section Break", "label": "Purchasing"},
		{
			"fieldname": "stock_warehouse",
			"fieldtype": "Link",
			"options": "Warehouse",
			"label": "Stock Warehouse",
			"description": "Stock is counted in this warehouse and the ones under it.",
		},
		{
			"fieldname": "usage_days",
			"fieldtype": "Int",
			"label": "Usage Window (Days)",
			"default": str(DEFAULT_USAGE_DAYS),
			"description": "How many recent days the daily usage is counted over.",
		},
		{
			"fieldname": "reorder_mode",
			"fieldtype": "Select",
			"label": "Reorder Mode",
			"options": f"{REORDER_MODE_TYPED}\n{REORDER_MODE_USAGE}",
			"default": DEFAULT_REORDER_MODE,
			"description": "Who sets the Auto re-order rows: you, or the usage job.",
		},
		{
			"fieldname": "cover_days",
			"fieldtype": "Int",
			"label": "Order Cover (Days)",
			"default": str(DEFAULT_COVER_DAYS),
			"description": "How many days of usage one order covers.",
		},
		{
			"fieldname": "safety_days",
			"fieldtype": "Int",
			"label": "Safety Days",
			"default": str(DEFAULT_SAFETY_DAYS),
			"description": "Extra days of usage kept as a buffer.",
		},
		{
			"fieldname": "usage_stock_entry_types",
			"fieldtype": "Table MultiSelect",
			"options": "Usage Stock Entry Type",
			"label": "Usage Stock Entry Types",
			"description": "Stock entries of these types count as usage.",
		},
		{
			"fieldname": "add_lead_time_demand",
			"fieldtype": "Check",
			"label": "Add Lead Time Demand",
			"default": "1",
			"description": "Add the usage during the lead time to the reorder level.",
		},
		{
			"fieldname": "pi_price_tolerance",
			"fieldtype": "Percent",
			"label": "PI Price Tolerance",
			"default": "5",
			"description": "How many percent an invoice price may differ from the price list.",
		},
		{
			"fieldname": "po_excel_template",
			"fieldtype": "Attach",
			"label": "PO Excel template",
			"description": f'The Excel file "Send to supplier" fills. Empty: the blank template ({BLANK_TEMPLATE_URL}).',
		},
	]


def contact_fields() -> list[dict]:
	"""Marks a Contact of a supplier as a recipient of the Purchase Order email (recipients.py)."""
	return [
		{
			"fieldname": "purchase_order_email",
			"fieldtype": "Select",
			"label": "Purchase Order email",
			"options": "\nTo\nCC",
			"description": "Send to supplier on a Purchase Order sends to this contact as To or CC",
		}
	]


def purchase_order_fields() -> list[dict]:
	return [
		{
			"fieldname": "sent_to_supplier_on",
			"fieldtype": "Datetime",
			"label": "Sent to supplier on",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "eval:doc.sent_to_supplier_on",
		},
		{
			"fieldname": "sent_to_supplier_by",
			"fieldtype": "Link",
			"options": "User",
			"label": "Sent to supplier by",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "eval:doc.sent_to_supplier_on",
		},
	]


def item_fields() -> list[dict]:
	"""The usage section of Item. The usage job (`usage/job.py`) writes it; nobody types in it."""
	return [
		{
			"fieldname": "hub_erp_usage_section",
			"fieldtype": "Section Break",
			"label": "Usage",
			"collapsible": 1,
		},
		{
			"fieldname": "daily_usage",
			"fieldtype": "Float",
			"label": "Daily Usage",
			"read_only": 1,
			"no_copy": 1,
			"description": "Stock that left per day, over the Usage Window.",
		},
		{
			"fieldname": "hub_erp_usage_column",
			"fieldtype": "Column Break",
		},
		{
			"fieldname": "usage_from",
			"fieldtype": "Date",
			"label": "Usage From",
			"read_only": 1,
			"no_copy": 1,
			"description": "The day of the first stock outflow in the usage window. Empty: no outflow in it.",
		},
		{
			"fieldname": "usage_updated_on",
			"fieldtype": "Datetime",
			"label": "Usage Updated On",
			"read_only": 1,
			"no_copy": 1,
			"description": "When the usage job last changed these values.",
		},
	]
