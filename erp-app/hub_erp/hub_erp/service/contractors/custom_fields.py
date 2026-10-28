# License: MIT
"""The custom fields of the contractors, made on every install and migrate with the other service fields.

- Supplier, section "Contractor" (the form shows it only for a Supplier of the contractor group, `public/js/supplier.js`):
  `postal_code_prefixes` and `contractor_territories` (the area it serves), `contractor_skills` (Contractor Skill rows),
  `labor_pricing` (`pricing.py`) and `job_email` (where a booked visit is sent).
- Task (the visit): `contractor`, the Supplier that takes it, and `no_contractor_reason`, why none does. Book visit fills
  them (`api.book_visit`). `required_skills` (Required Skill rows), the skills it needs; its model's skills are added
  (`visit_skills.py`).
- Support Settings, section "Contractors" (`settings.py`).
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.service.contractors import settings
from hub_erp.service.contractors.pricing import LABOR_PRICINGS
from hub_erp.service.contractors.skills import IMPORTANCES

SUPPLIER = "Supplier"
TASK = "Task"
SUPPORT_SETTINGS = "Support Settings"

# The last field of the Supplier's first section, so the contractor section follows it on the Details tab.
SUPPLIER_ANCHOR = "image"
# The visit's place on the Task (`service/custom_fields.py`): the contractor goes under it.
TASK_ANCHOR = "territory"
SETTINGS_ANCHOR = "field_service_project"


def apply_contractor_fields() -> None:
	create_custom_fields(
		{
			SUPPLIER: after(supplier_fields(), SUPPLIER_ANCHOR),
			TASK: after(task_fields(), TASK_ANCHOR),
			SUPPORT_SETTINGS: after(support_settings_fields(), SETTINGS_ANCHOR),
		}
	)


def supplier_fields() -> list[dict]:
	return [
		{"fieldname": "contractor_section", "fieldtype": "Section Break", "label": "Contractor"},
		{
			"fieldname": "postal_code_prefixes",
			"fieldtype": "Small Text",
			"label": "Areas Served (Postal Code Prefixes)",
			"description": "A visit whose postal code starts with one of these is in the area. Separate them with commas: "
			"787, 786.",
		},
		{
			"fieldname": "contractor_territories",
			"fieldtype": "Table MultiSelect",
			"options": "Territory Item",
			"label": "Territories",
			"description": "A visit in one of these territories, or in a territory under one, is in the area too.",
		},
		{
			"fieldname": "contractor_skills",
			"fieldtype": "Table MultiSelect",
			"options": "Contractor Skill",
			"label": "Skills",
			"description": "What this contractor can do, such as the models it is certified to repair.",
		},
		{"fieldname": "column_break_contractor", "fieldtype": "Column Break"},
		{
			"fieldname": "labor_pricing",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(LABOR_PRICINGS),
			"label": "Labor Pricing",
			"description": "The amounts are the prices of the Visit Fee and Labor Hour Items of Support Settings on this "
			"supplier's Price List.",
		},
		{
			"fieldname": "job_email",
			"fieldtype": "Data",
			"options": "Email",
			"label": "Email for Job Requests",
			"description": "Book visit sends the visit here, with the Email Template of Support Settings.",
		},
	]


def task_fields() -> list[dict]:
	return [
		{
			"fieldname": "contractor",
			"fieldtype": "Link",
			"options": SUPPLIER,
			"label": "Contractor",
			"search_index": 1,
			"description": "The outside company that takes this visit. Filled by Book visit.",
		},
		{
			"fieldname": "no_contractor_reason",
			"fieldtype": "Small Text",
			"label": "No Contractor Reason",
			"depends_on": "eval:!doc.contractor",
			"description": "Why no contractor takes this visit. Book visit asks for it.",
		},
		{
			"fieldname": "required_skills",
			"fieldtype": "Table",
			"options": "Required Skill",
			"label": "Required Skills",
			"description": "The skills a contractor needs for this visit. The skills of its model are added when the model "
			"is set.",
		},
	]


def support_settings_fields() -> list[dict]:
	return [
		{"fieldname": "contractor_settings_section", "fieldtype": "Section Break", "label": "Contractors"},
		{
			"fieldname": settings.GROUP,
			"fieldtype": "Link",
			"options": "Supplier Group",
			"label": "Contractor Supplier Group",
			"description": "A contractor is a Supplier in this group, or in a group under it. The Contractor Explorer and "
			"Book visit list them.",
		},
		{
			"fieldname": settings.VISIT_FEE_ITEM,
			"fieldtype": "Link",
			"options": "Item",
			"label": "Visit Fee Item",
			"description": "The service Item whose price on a contractor's Price List is its fee for one visit.",
		},
		{
			"fieldname": settings.LABOR_HOUR_ITEM,
			"fieldtype": "Link",
			"options": "Item",
			"label": "Labor Hour Item",
			"description": "The service Item whose price on a contractor's Price List is its rate for one hour.",
		},
		{"fieldname": "column_break_contractor_settings", "fieldtype": "Column Break"},
		{
			"fieldname": settings.ESTIMATE_HOURS,
			"fieldtype": "Float",
			"label": "Hours in a Cost Estimate",
			"default": str(settings.DEFAULT_ESTIMATE_HOURS),
			"description": "The hours of a visit that the estimate of an hourly contractor counts. The person who books "
			"can change it.",
		},
		{
			"fieldname": settings.JOB_EMAIL_TEMPLATE,
			"fieldtype": "Link",
			"options": "Email Template",
			"label": "Contractor Job Email Template",
			"description": "What Book visit sends to the contractor's Email for Job Requests, with the visit's fields. "
			"Empty: no email is sent.",
		},
		{
			"fieldname": settings.MODEL_SKILL_IMPORTANCE,
			"fieldtype": "Select",
			"options": "\n".join(IMPORTANCES),
			"label": "A Visit Needs Its Model's Skills As",
			"default": settings.DEFAULT_MODEL_SKILL_IMPORTANCE,
			"description": "The skills of a visit's model are added to its Required Skills with this importance.",
		},
	]
