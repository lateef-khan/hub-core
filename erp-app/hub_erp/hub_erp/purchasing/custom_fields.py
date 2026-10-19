# License: MIT
"""The custom fields of purchasing: the order cycle on Supplier Group, the purchasing section on Buying
Settings, the read-only usage section on Item that the usage job fills, the PO recipients on Supplier, and
the sent stamp on Purchase Order.

- Supplier `po_email_to` and `po_email_cc`: who "Send to supplier" mails (recipients.py).
- Purchase Order `sent_to_supplier_on` and `sent_to_supplier_by`: set by "Send to supplier"
  (send_to_supplier.py). A draft PO that has them is "Sent"; one that has not is "Draft".
- Buying Settings `po_excel_template` and `po_email_template`: the Excel layout and the Email Template
  "Send to supplier" uses. email_template.py makes the starting template and fills this in once.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
A section goes after the last field ERPNext itself declares, so a field another app adds is not pushed
around. The usage section of Item goes after the reorder rules instead: Item's last field opens its
Connections tab.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.order_cycle import WEEKDAYS

SUPPLIER_GROUP = "Supplier Group"
BUYING_SETTINGS = "Buying Settings"
ITEM = "Item"
# The last field of Item's "Auto re-order" section, in its Inventory tab: the usage goes beside the reorder rules.
ITEM_ANCHOR = "reorder_levels"
SUPPLIER = "Supplier"
PURCHASE_ORDER = "Purchase Order"
BLANK_TEMPLATE_URL = "/assets/hub_erp/files/po_excel_blank.xlsx"
LATER_RELEASE = "The job that uses this comes in a later release."


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each section follows an ERPNext field."""
	create_custom_fields(
		{
			SUPPLIER_GROUP: after(supplier_group_fields(), last_native_field(SUPPLIER_GROUP)),
			BUYING_SETTINGS: after(buying_settings_fields(), last_native_field(BUYING_SETTINGS)),
			ITEM: after(item_fields(), ITEM_ANCHOR),
			SUPPLIER: after(supplier_fields(), "prevent_pos"),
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
			"description": "Set when the purchase orders for the group are made. " + LATER_RELEASE,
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
			"description": "The warehouse, with all the warehouses under it, that purchasing counts stock in. "
			"It must be set for the usage job to work: while it is empty, the job does nothing.",
		},
		{
			"fieldname": "usage_months",
			"fieldtype": "Int",
			"label": "Usage Months",
			"default": "6",
			"description": "How many months of past stock outflow make the monthly usage of an item.",
		},
		{
			"fieldname": "cover_months",
			"fieldtype": "Int",
			"label": "Cover Months",
			"default": "6",
			"description": "How many months of usage an order covers: the reorder quantity of the item's Auto re-order row.",
		},
		{
			"fieldname": "usage_stock_entry_types",
			"fieldtype": "Table MultiSelect",
			"options": "Usage Stock Entry Type",
			"label": "Usage Stock Entry Types",
			"description": "The Stock Entry Types whose stock outflow counts as usage. A Material Transfer counts only "
			"when it moves stock to a warehouse outside the stock warehouse.",
		},
		{
			"fieldname": "add_lead_time_demand",
			"fieldtype": "Check",
			"label": "Add Lead Time Demand",
			"default": "0",
			"description": "Add the usage during an item's lead time days to its reorder level.",
		},
		{
			"fieldname": "reminder_role",
			"fieldtype": "Link",
			"options": "Role",
			"label": "Reminder Role",
			"default": "Purchase User",
			"description": "The users with this role get the reminder bell. " + LATER_RELEASE,
		},
		{
			"fieldname": "reminder_recipients",
			"fieldtype": "Table",
			"options": "Reminder Recipient",
			"label": "Reminder Recipients",
			"description": "The Users and Contacts who get the reminder email. " + LATER_RELEASE,
		},
		{
			"fieldname": "pi_price_tolerance",
			"fieldtype": "Percent",
			"label": "PI Price Tolerance",
			"default": "5",
			"description": "How far, in percent, a supplier's invoice price may be from the price list and "
			"still be accepted. " + LATER_RELEASE,
		},
		{
			"fieldname": "po_excel_template",
			"fieldtype": "Attach",
			"label": "PO Excel template",
			"description": 'The .xlsx that "Send to supplier" fills with the PO lines: one header row, matched by '
			f"header text. Empty: the blank template ({BLANK_TEMPLATE_URL}).",
		},
		{
			"fieldname": "po_email_template",
			"fieldtype": "Link",
			"options": "Email Template",
			"label": "PO email template",
			"description": 'The Email Template that "Send to supplier" renders against the Purchase Order for the '
			"email's subject and body. Jinja can use the PO's fields, such as {{ name }} and {{ supplier_name }}.",
		},
	]


def supplier_fields() -> list[dict]:
	return [
		{
			"fieldname": "po_email_to",
			"fieldtype": "Small Text",
			"label": "PO email To",
			"description": 'Where "Send to supplier" mails a Purchase Order. Addresses separated by commas or new lines.',
		},
		{
			"fieldname": "po_email_cc",
			"fieldtype": "Small Text",
			"label": "PO email CC",
			"description": "Copied on the same email. Addresses separated by commas or new lines.",
		},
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
			"fieldname": "monthly_usage",
			"fieldtype": "Float",
			"label": "Monthly Usage",
			"read_only": 1,
			"no_copy": 1,
			"description": "The stock that left the stock warehouse in the last Usage Months, divided by Usage Months. "
			"The usage job also keeps from it the item's one Auto re-order row with request type Purchase and a "
			"warehouse inside the stock warehouse. For numbers of your own, use another request type or a "
			"warehouse outside the stock warehouse.",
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
