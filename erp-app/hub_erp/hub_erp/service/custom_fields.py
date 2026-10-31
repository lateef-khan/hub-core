# License: MIT
"""The custom fields of the service side: coverage periods on Item, the unit a plan covers on a Sales Invoice
line, the "Warranty and Service" section of Support Settings, and the warranty expense account on Company.

- Item `warranty_labor_period`: the days of labor coverage. Blank: the same as ERPNext's `warranty_period`;
  0: no labor coverage.
- Item `is_warranty_plan`, `plan_parts_period`, `plan_labor_period`: an Item that is an extended warranty
  plan, sold on a Sales Invoice. Its periods are totals from the start of the unit's warranty, not extra
  days; the unit is covered until the latest end date (`rule.py`).
- Item `warranty_terms`: its Warranty Terms, a component, a use and days or lifetime per row (`terms.py`).
- Sales Invoice Item `covers_serial_no`: the unit a plan line covers.
- Support Settings `warranty_starts_on`: Delivery date or Invoice date (`settings.py`).
- Company `warranty_expense_account`: where the cost of free parts goes (`billing.set_warranty_expense_account`).
- Issue `serial_no`, `item_code`: the unit a customer reports on (`claims.py`). `conversation_url`: the link to the
  chat or call the case came from; the form has an "Open chat" button for it. `resolution_type`: how a case solved remotely
  was solved (`solve_remotely.py`).
- Warranty Claim `issue`, `sales_order`: the Issue it serves and the Sales Order that bills it. `parts_covered`,
  `labor_covered`: what the unit's coverage says. `coverage_override`, `override_reason`, `override_by`, `override_on`
  (permlevel 1): the approver's override of the coverage (`warranty_gate.py`). `parts`: the Warranty Claim Part rows.
- Serial No `installed_at`, `installation_date`, `installation_note`: where and when the unit was installed,
  filled from the Installation Note (`installation.py`); the installed base is a list of these units.
- Support Settings `field_service_project`: the Project a new visit Task goes under (`visits.py`).
  `warranty_approver_role`: the role that may override the coverage on a claim (`warranty_gate.py`).
- Task: the visit (`visits.py`). Where it is (`customer`, `service_address`, `territory`), the unit (`serial_no`,
  `item_code`), what it serves (`warranty_claim`, `maintenance_schedule_detail`; `make_claim` marks a visit
  of an Issue with no claim yet), and how it ended
  (`completion_status`, `work_done`, `signed_by`, `customer_signature`).

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this
declaration, so a second run changes nothing. No ERPNext field is changed, hidden or made read-only.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.service.settings import (
	APPROVER_ROLE,
	DEFAULT_APPROVER_ROLE,
	DEFAULT_STARTS_ON,
	DELIVERY_DATE,
	INVOICE_DATE,
)

ITEM = "Item"
SALES_INVOICE_ITEM = "Sales Invoice Item"
SUPPORT_SETTINGS = "Support Settings"
COMPANY = "Company"
ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SERIAL_NO = "Serial No"
TASK = "Task"

# The last field before the "Details" section. ERPNext's Task has a tab break right after `description`, so a field
# placed there falls in the Dependencies tab; this places the visit in the first tab, with the planned window.
TASK_ANCHOR = "is_milestone"

COMPLETION_STATUSES = ("Partially Completed", "Fully Completed")

# The Warranty Claim's override fields: only a role with Write at this level changes them (`warranty_gate.py`).
OVERRIDE_PERMLEVEL = 1


def apply_custom_fields() -> None:
	"""Makes the fields of every doctype. Each follows an ERPNext field."""
	create_custom_fields(
		{
			ITEM: after(item_fields(), "warranty_period")
			+ after(item_plan_fields(), "max_discount")
			+ after(item_term_fields(), "plan_labor_period"),
			SALES_INVOICE_ITEM: after(sales_invoice_item_fields(), "item_name"),
			SUPPORT_SETTINGS: after(support_settings_fields(), last_native_field(SUPPORT_SETTINGS)),
			COMPANY: after(company_fields(), "default_expense_account"),
			ISSUE: after(issue_fields(), "issue_type")
			+ after(issue_resolution_fields(), "resolution_details"),
			WARRANTY_CLAIM: after(claim_link_fields(), "customer")
			+ after(claim_coverage_fields(), "amc_expiry_date"),
			SERIAL_NO: after(serial_no_fields(), "customer"),
			TASK: after(task_fields(), TASK_ANCHOR),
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


def item_term_fields() -> list[dict]:
	"""On the Sales tab, after the plan fields, so a non-stock Item (whose Warranty Period ERPNext hides) shows them."""
	return [
		{
			"fieldname": "warranty_terms_section",
			"fieldtype": "Section Break",
			"label": "Warranty Terms",
			"collapsible": 1,
		},
		{
			"fieldname": "warranty_terms",
			"fieldtype": "Table",
			"options": "Item Warranty Term",
			"label": "Warranty Terms",
			"description": "How long a unit of this Item is covered, component by component, for each use. A row with no "
			"use is for any use. Empty: the Warranty Period and the Warranty Labor Period are the default Parts and Labor.",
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
		{
			"fieldname": "field_service_project",
			"fieldtype": "Link",
			"options": "Project",
			"label": "Field Service Project",
			"description": "The Project a new visit (a Task made from a Warranty Claim or a Maintenance Schedule) goes "
			"under. Empty: the visit has no Project.",
		},
		{
			"fieldname": APPROVER_ROLE,
			"fieldtype": "Link",
			"options": "Role",
			"label": "Warranty Approver Role",
			"default": DEFAULT_APPROVER_ROLE,
			"description": "The role that may tick Coverage Override on a Warranty Claim, to give a line under the "
			f"warranty that the coverage does not cover. Empty: {DEFAULT_APPROVER_ROLE}.",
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
		{
			"fieldname": "conversation_url",
			"fieldtype": "Data",
			"options": "URL",
			"label": "Conversation",
			"description": "The link to the chat or call this case came from. The AI agent fills it when it opens "
			"the Issue; the form's Open chat button opens it.",
		},
	]


def issue_resolution_fields() -> list[dict]:
	return [
		{
			"fieldname": "resolution_type",
			"fieldtype": "Link",
			"options": "Resolution Type",
			"label": "Resolution Type",
			"description": 'How the case was solved, when it was solved with "Solved remotely".',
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
			"changes. It can be ticked only while the coverage covers parts, or with Coverage Override.",
		},
		{"fieldname": "column_break_service_coverage", "fieldtype": "Column Break"},
		{
			"fieldname": "labor_covered",
			"fieldtype": "Check",
			"label": "Labor Covered",
			"description": "The same, for the technician's time.",
		},
		{
			"fieldname": "section_coverage_override",
			"fieldtype": "Section Break",
			"label": "Coverage Override",
			"collapsible": 1,
			"collapsible_depends_on": "coverage_override",
		},
		{
			"fieldname": "coverage_override",
			"fieldtype": "Check",
			"label": "Coverage Override",
			"no_copy": 1,
			"permlevel": OVERRIDE_PERMLEVEL,
			"description": "Ticked by the Warranty Approver Role of Support Settings: the lines may be Covered even "
			"where the unit's coverage does not cover them.",
		},
		{
			"fieldname": "override_reason",
			"fieldtype": "Small Text",
			"label": "Override Reason",
			"no_copy": 1,
			"permlevel": OVERRIDE_PERMLEVEL,
			"depends_on": "coverage_override",
			"mandatory_depends_on": "coverage_override",
		},
		{"fieldname": "column_break_coverage_override", "fieldtype": "Column Break"},
		{
			"fieldname": "override_by",
			"fieldtype": "Link",
			"options": "User",
			"label": "Override By",
			"no_copy": 1,
			"read_only": 1,
			"permlevel": OVERRIDE_PERMLEVEL,
			"depends_on": "coverage_override",
		},
		{
			"fieldname": "override_on",
			"fieldtype": "Datetime",
			"label": "Override On",
			"no_copy": 1,
			"read_only": 1,
			"permlevel": OVERRIDE_PERMLEVEL,
			"depends_on": "coverage_override",
		},
		{"fieldname": "section_service_parts", "fieldtype": "Section Break", "label": "Items"},
		{
			"fieldname": "parts",
			"fieldtype": "Table",
			"options": "Warranty Claim Part",
			"label": "Items",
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


def task_fields() -> list[dict]:
	"""The visit, in two sections of the Task's first tab: where and what it serves, and how it ended."""
	required_when_done = (
		'eval:doc.status == "Completed" && (doc.warranty_claim || doc.maintenance_schedule_detail)'
	)
	return [
		{"fieldname": "section_service_visit", "fieldtype": "Section Break", "label": "Service Visit"},
		{
			"fieldname": "warranty_claim",
			"fieldtype": "Link",
			"options": "Warranty Claim",
			"label": "Warranty Claim",
			"search_index": 1,
			"no_copy": 1,
			"description": "The order this visit serves. A Completed visit closes it.",
		},
		{
			"fieldname": "make_claim",
			"fieldtype": "Check",
			"label": "Make Warranty Claim on Save",
			"hidden": 1,
			"no_copy": 1,
			"description": "Set on a visit opened from an Issue with no claim: its first save makes the claim.",
		},
		{
			"fieldname": "maintenance_schedule_detail",
			"fieldtype": "Link",
			"options": "Maintenance Schedule Detail",
			"label": "Maintenance Schedule Row",
			"search_index": 1,
			"no_copy": 1,
			"read_only": 1,
			"description": "The planned visit of a Maintenance Schedule this Task serves. A Completed visit marks the row done.",
		},
		{
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"label": "Customer",
			"fetch_from": "warranty_claim.customer",
			"fetch_if_empty": 1,
		},
		{"fieldname": "column_break_service_visit", "fieldtype": "Column Break"},
		{
			"fieldname": "serial_no",
			"fieldtype": "Link",
			"options": "Serial No",
			"label": "Serial No",
			"fetch_from": "warranty_claim.serial_no",
			"fetch_if_empty": 1,
		},
		{
			"fieldname": "item_code",
			"fieldtype": "Link",
			"options": "Item",
			"label": "Item Code",
			"fetch_from": "serial_no.item_code",
			"read_only": 1,
		},
		{
			"fieldname": "service_address",
			"fieldtype": "Link",
			"options": "Address",
			"label": "Service Address",
			"fetch_from": "warranty_claim.customer_address",
			"fetch_if_empty": 1,
		},
		{
			"fieldname": "territory",
			"fieldtype": "Link",
			"options": "Territory",
			"label": "Territory",
			"fetch_from": "warranty_claim.territory",
			"fetch_if_empty": 1,
			"description": "For an Assignment Rule that sends the visit to a technician.",
		},
		{"fieldname": "section_service_result", "fieldtype": "Section Break", "label": "Visit Result"},
		{
			"fieldname": "completion_status",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(COMPLETION_STATUSES),
			"label": "Completion Status",
			"mandatory_depends_on": required_when_done,
			"description": "Fully Completed closes the Warranty Claim. Partially Completed keeps it open.",
		},
		{
			"fieldname": "work_done",
			"fieldtype": "Small Text",
			"label": "Work Done",
			"description": "Copied to the Warranty Claim's Resolution Details when the visit is Fully Completed.",
		},
		{"fieldname": "column_break_service_result", "fieldtype": "Column Break"},
		{"fieldname": "signed_by", "fieldtype": "Data", "label": "Signed By"},
		{"fieldname": "customer_signature", "fieldtype": "Signature", "label": "Customer Signature"},
	]
