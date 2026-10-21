# License: MIT
"""The custom fields of the service side: coverage periods on Item, the unit a plan covers on a Sales Invoice
line, the "Warranty and Service" section of Support Settings, and the warranty expense account on Company.

- Item `warranty_labor_period`: the days of labor coverage. Blank: the same as ERPNext's `warranty_period`;
  0: no labor coverage.
- Item `is_warranty_plan`, `plan_parts_period`, `plan_labor_period`: an Item that is an extended warranty
  plan, sold on a Sales Invoice. Its periods are totals from the start of the unit's warranty, not extra
  days; the unit is covered until the latest end date (`rule.py`).
- Sales Invoice Item `covers_serial_no`: the unit a plan line covers.
- Support Settings `warranty_starts_on`: Delivery date or Invoice date (`settings.py`).
- Company `warranty_expense_account`: where the cost of covered parts goes (used by the billing that follows).
- Issue `serial_no`, `item_code`: the unit a customer reports on (`claims.py`).
- Warranty Claim `issue`, `sales_order`: the Issue it serves and the Sales Order that bills it. `parts_covered`,
  `labor_covered`: what the unit's coverage says, a person's to change. `parts`: the Warranty Claim Part rows.
- Serial No `installed_at`, `installation_date`, `installation_note`: where and when the unit was installed,
  filled from the Installation Note (`installation.py`); the installed base is a list of these units.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.service.settings import DEFAULT_STARTS_ON, DELIVERY_DATE, INVOICE_DATE

ITEM = "Item"
SALES_INVOICE_ITEM = "Sales Invoice Item"
SUPPORT_SETTINGS = "Support Settings"
COMPANY = "Company"
ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SERIAL_NO = "Serial No"


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each follows an ERPNext field."""
	create_custom_fields(
		{
			ITEM: after(item_fields(), "warranty_period") + after(item_plan_fields(), "max_discount"),
			SALES_INVOICE_ITEM: after(sales_invoice_item_fields(), "item_name"),
			SUPPORT_SETTINGS: after(support_settings_fields(), last_native_field(SUPPORT_SETTINGS)),
			COMPANY: after(company_fields(), "default_expense_account"),
			ISSUE: after(issue_fields(), "issue_type"),
			WARRANTY_CLAIM: after(claim_link_fields(), "customer")
			+ after(claim_coverage_fields(), "amc_expiry_date"),
			SERIAL_NO: after(serial_no_fields(), "customer"),
		}
	)


def item_fields() -> list[dict]:
	return [
		{
			"fieldname": "warranty_labor_period",
			"fieldtype": "Data",
			"label": "Warranty Labor Period (in days)",
			"depends_on": "eval:doc.is_stock_item",
			"description": "Days of labor covered, from the start date. Blank: the same as the Warranty Period. "
			"0: labor is not covered.",
		},
	]


def item_plan_fields() -> list[dict]:
	"""On the Sales tab: a plan is a sales Item and usually not a stock Item, so the Inventory tab is hidden."""
	return [
		{
			"fieldname": "is_warranty_plan",
			"fieldtype": "Check",
			"label": "Is Warranty Plan",
			"description": "An extended warranty plan, sold on a Sales Invoice line that names the unit it covers.",
		},
		{
			"fieldname": "plan_parts_period",
			"fieldtype": "Int",
			"label": "Plan Parts Period (in days)",
			"depends_on": "eval:doc.is_warranty_plan",
			"description": "Total days parts are covered, from the start of the unit's warranty. "
			"Not added to the Warranty Period: the unit is covered until the later end date.",
		},
		{
			"fieldname": "plan_labor_period",
			"fieldtype": "Data",
			"label": "Plan Labor Period (in days)",
			"depends_on": "eval:doc.is_warranty_plan",
			"description": "Total days labor is covered. Blank: the same as the Plan Parts Period. 0: labor is not covered.",
		},
	]


def sales_invoice_item_fields() -> list[dict]:
	return [
		{
			"fieldname": "is_warranty_plan",
			"fieldtype": "Check",
			"label": "Is Warranty Plan",
			"fetch_from": "item_code.is_warranty_plan",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "covers_serial_no",
			"fieldtype": "Link",
			"options": "Serial No",
			"label": "Covers Serial No",
			"depends_on": "eval:doc.is_warranty_plan",
			"description": "The unit this plan covers. Empty: the one unit on the invoice, if there is one; "
			"otherwise the plan waits as a draft Warranty Coverage.",
		},
	]


def support_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "hub_erp_warranty_section",
			"fieldtype": "Section Break",
			"label": "Warranty and Service",
		},
		{
			"fieldname": "warranty_starts_on",
			"fieldtype": "Select",
			"label": "Warranty Starts On",
			"options": f"{DELIVERY_DATE}\n{INVOICE_DATE}",
			"default": DEFAULT_STARTS_ON,
			"description": f"{DELIVERY_DATE}: the standard warranty of a unit starts on the day of its Delivery Note. "
			f"{INVOICE_DATE}: on the day of the Sales Invoice that bills it.",
		},
	]


def company_fields() -> list[dict]:
	return [
		{
			"fieldname": "warranty_expense_account",
			"fieldtype": "Link",
			"options": "Account",
			"label": "Warranty Expense Account",
			"link_filters": '[["Account", "root_type", "=", "Expense"], ["Account", "is_group", "=", 0]]',
			"description": "Where the cost of parts given under warranty is posted.",
		}
	]


def issue_fields() -> list[dict]:
	return [
		{
			"fieldname": "serial_no",
			"fieldtype": "Link",
			"options": "Serial No",
			"label": "Serial No",
			"search_index": 1,
			"description": "The unit the customer reports on. The form shows what its coverage says.",
		},
		{
			"fieldname": "item_code",
			"fieldtype": "Link",
			"options": "Item",
			"label": "Item Code",
			"fetch_from": "serial_no.item_code",
			"read_only": 1,
		},
	]


def claim_link_fields() -> list[dict]:
	return [
		{
			"fieldname": "issue",
			"fieldtype": "Link",
			"options": "Issue",
			"label": "Issue",
			"no_copy": 1,
			"search_index": 1,
			"description": "The customer's report this claim serves. A claim can also start without one.",
		},
		{
			"fieldname": "sales_order",
			"fieldtype": "Link",
			"options": "Sales Order",
			"label": "Sales Order",
			"no_copy": 1,
			"description": "The order that bills the parts and labor of this claim.",
		},
	]


def claim_coverage_fields() -> list[dict]:
	"""The coverage section and the parts table, in the issue details of ERPNext's Warranty Claim."""
	return [
		{"fieldname": "section_service_coverage", "fieldtype": "Section Break", "label": "Coverage"},
		{
			"fieldname": "parts_covered",
			"fieldtype": "Check",
			"label": "Parts Covered",
			"description": "From the unit's coverage on the Issue Date when the claim is new or its Serial No "
			"changes. Change it when the company decides otherwise.",
		},
		{"fieldname": "column_break_service_coverage", "fieldtype": "Column Break"},
		{
			"fieldname": "labor_covered",
			"fieldtype": "Check",
			"label": "Labor Covered",
			"description": "The same, for the technician's time.",
		},
		{"fieldname": "section_service_parts", "fieldtype": "Section Break", "label": "Parts"},
		{
			"fieldname": "parts",
			"fieldtype": "Table",
			"options": "Warranty Claim Part",
			"label": "Parts",
			"no_copy": 1,
		},
	]


def serial_no_fields() -> list[dict]:
	return [
		{
			"fieldname": "installed_at",
			"fieldtype": "Link",
			"options": "Address",
			"label": "Installed At",
			"description": "Where the unit is installed. Filled from the address of its Installation Note.",
		},
		{
			"fieldname": "installation_date",
			"fieldtype": "Date",
			"label": "Installation Date",
			"description": "The day the unit was installed. Filled from its Installation Note.",
		},
		{
			"fieldname": "installation_note",
			"fieldtype": "Link",
			"options": "Installation Note",
			"label": "Installation Note",
			"read_only": 1,
			"no_copy": 1,
			"description": "The note that filled the two fields above. The record is cleared when the unit leaves "
			"its customer. A record typed by hand has none.",
		},
	]
