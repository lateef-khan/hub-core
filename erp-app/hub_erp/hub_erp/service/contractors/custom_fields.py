# License: MIT
"""The custom fields of the contractors, made on every install and migrate with the other service fields.

- Supplier, section "Contractor" (the form shows it only for a Supplier of the contractor group, `public/js/supplier.js`):
  `postal_code_prefixes` and `contractor_territories` (the area it serves), `contractor_skills` (Contractor Skill rows),
  and `labor_pricing` (`pricing.py`). An offer, and the job of an accepted offer, go to ERPNext's own Supplier `email_id`,
  the email of its primary contact.
- Task (the visit): `contractor`, the Supplier that takes it, and `no_contractor_reason`, why none does. A contractor's
  Accept fills the first (`offers.answer`), and Book visit the second (`api.book_visit`). `required_skills` (Required
  Skill rows), the skills it needs; its model's skills are added (`visit_skills.py`). `dealer`, the dealer Customer whose
  preferred contractors rank first, from the unit's Serial No. `assignment_status` and `assignment_note`: where the offers
  of an assignment rule stand (`offers.py`). `contractor_hours`, `other_parts_used`, `customer_not_present` and
  `not_present_reason`: what the contractor writes in Field Service's Finish form besides ERPNext's Work Done and the
  customer's signature (`portal.finish_visit`). `contractor_email` and `review_note`: where to send the contractor's Notifications, and why the office sent a result back (`review.py`, `review_notification.py`).
- Customer, section "Preferred Contractors": `preferred_contractors` (Preferred Contractor rows). Every Customer can have them.
- Support Settings, section "Contractors" (`settings.py`).
- Assignment Rule, sections "Contractors" and "Ranking" of an "Offer in Turn" rule to a Supplier (`service/offer_rules`),
  after the rule's own fields: the conditions `offer_brand`, `offer_item_group`, `offer_territory` and
  `offer_needs_dealer` (`assignment_rule.applies`), who the rule may offer a job to by itself, `offer_preferred`,
  `offer_others` and `offer_skill` (`assignment_rule.may_offer`), and the ranking steps, each on or off, in a fixed order
  (`ranking.RankingSteps`).
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after, last_native_field
from hub_erp.service.contractors import settings
from hub_erp.service.contractors.pricing import LABOR_PRICINGS
from hub_erp.service.contractors.skills import IMPORTANCES
from hub_erp.service.offer_rules.names import OFFER_IN_TURN, RULE

SUPPLIER = "Supplier"
TASK = "Task"
SUPPORT_SETTINGS = "Support Settings"
CUSTOMER = "Customer"

# Where the offers of a visit stand. Blank: no rule offered it, or the visit closed before a contractor took it.
OFFERED = "Offered"
ACCEPTED = "Accepted"
NEEDS_PERSON = "Needs a Person"
BOOKED = "Booked by a Person"
ASSIGNMENT_STATUSES = (OFFERED, ACCEPTED, NEEDS_PERSON, BOOKED)

# The last field of the Supplier's first section, so the contractor section follows it on the Details tab.
SUPPLIER_ANCHOR = "image"
# The visit's place on the Task (`service/custom_fields.py`): the contractor goes under it.
TASK_ANCHOR = "territory"
SETTINGS_ANCHOR = "field_service_project"
# The last field of an offer rule's own fields (`offer_rules/rule_type.py`).
RULE_ANCHOR = "offer_max_offers"
TO_A_CONTRACTOR = f'eval:doc.rule === "{OFFER_IN_TURN}" && doc.offer_party_type === "{SUPPLIER}"'


def apply_contractor_fields() -> None:
	create_custom_fields(
		{
			SUPPLIER: after(supplier_fields(), SUPPLIER_ANCHOR),
			TASK: after(task_fields(), TASK_ANCHOR),
			SUPPORT_SETTINGS: after(support_settings_fields(), SETTINGS_ANCHOR),
			CUSTOMER: after(customer_fields(), last_native_field(CUSTOMER)),
			RULE: after(rule_fields(), RULE_ANCHOR),
		}
	)


def rule_fields() -> list[dict]:
	return [
		{
			"fieldname": "offer_contractor_section",
			"fieldtype": "Section Break",
			"label": "Contractors",
			"depends_on": TO_A_CONTRACTOR,
			"description": "The visits this rule is for. A blank condition holds for every visit.",
		},
		{
			"fieldname": "offer_brand",
			"fieldtype": "Link",
			"options": "Brand",
			"label": "Brand",
			"description": "Of the visit's model, or of its template.",
		},
		{
			"fieldname": "offer_item_group",
			"fieldtype": "Link",
			"options": "Item Group",
			"label": "Item Group",
			"description": "The visit's model is in it, or in a group under it.",
		},
		{
			"fieldname": "offer_territory",
			"fieldtype": "Link",
			"options": "Territory",
			"label": "Territory",
			"description": "The visit is in it, or in a territory under it.",
		},
		{
			"fieldname": "offer_needs_dealer",
			"fieldtype": "Check",
			"label": "Only Visits with a Dealer",
			"default": "0",
		},
		{"fieldname": "offer_contractor_column_break", "fieldtype": "Column Break"},
		{
			"fieldname": "offer_preferred",
			"fieldtype": "Check",
			"label": "Offer to a Preferred Contractor",
			"default": "1",
			"depends_on": "eval:doc.offer_by_itself",
		},
		{
			"fieldname": "offer_others",
			"fieldtype": "Check",
			"label": "Offer to Other Contractors",
			"default": "1",
			"depends_on": "eval:doc.offer_by_itself",
		},
		{
			"fieldname": "offer_skill",
			"fieldtype": "Link",
			"options": "Service Skill",
			"label": "Only Those with This Skill",
			"depends_on": "eval:doc.offer_by_itself && doc.offer_others",
			"description": "Other contractors are offered the visit only when they have this skill. Empty: any of them.",
		},
		{
			"fieldname": "offer_ranking_section",
			"fieldtype": "Section Break",
			"label": "Ranking",
			"depends_on": TO_A_CONTRACTOR,
			"description": "The contractors are ranked by these steps, in this order. A step that is off neither orders the "
			"list nor leaves anyone out.",
		},
		{
			"fieldname": "use_preferred",
			"fieldtype": "Check",
			"label": "Preferred Contractors First",
			"default": "1",
			"description": "The Preferred Contractors of the visit customer, else of its dealer, for the job area.",
		},
		{
			"fieldname": "use_area",
			"fieldtype": "Check",
			"label": "Those Who Serve the Area Next",
			"default": "1",
			"description": "By the contractor's postal code prefixes and territories.",
		},
		{
			"fieldname": "area_required",
			"fieldtype": "Check",
			"label": "Leave Out Those Outside the Area",
			"default": "0",
			"depends_on": "eval:doc.use_area",
			"description": "A preferred contractor stays.",
		},
		{
			"fieldname": "postal_prefix_length",
			"fieldtype": "Int",
			"label": "Postal Code Characters Compared",
			"default": "0",
			"non_negative": 1,
			"depends_on": "eval:doc.use_area || doc.use_preferred",
			"description": "Only this many characters of the job's postal code are compared with the prefixes. 0: all of it.",
		},
		{"fieldname": "offer_ranking_column_break", "fieldtype": "Column Break"},
		{
			"fieldname": "use_skills",
			"fieldtype": "Check",
			"label": "Those with the Required Skills Next",
			"default": "1",
			"description": "Every must-have skill first, then more nice-to-have skills.",
		},
		{
			"fieldname": "must_have_required",
			"fieldtype": "Check",
			"label": "Leave Out Those Who Lack a Must-Have Skill",
			"default": "0",
			"depends_on": "eval:doc.use_skills",
		},
		{
			"fieldname": "use_price",
			"fieldtype": "Check",
			"label": "The Lower Estimate Next",
			"default": "1",
			"description": "The estimate of a visit by the contractor's labor pricing.",
		},
		{
			"fieldname": "max_estimate",
			"fieldtype": "Currency",
			"label": "Leave Out an Estimate Above",
			"default": "0",
			"non_negative": 1,
			"depends_on": "eval:doc.use_price",
			"description": "0: no limit. A contractor with no estimate stays.",
		},
	]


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
			"fieldname": "dealer",
			"fieldtype": "Link",
			"options": CUSTOMER,
			"label": "Dealer",
			"fetch_from": "serial_no.dealer",
			"fetch_if_empty": 1,
			"description": "The visit customer's preferred contractors rank first, else this dealer's. Taken from the unit's "
			"Sold Through.",
		},
		{
			"fieldname": "assignment_status",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(ASSIGNMENT_STATUSES),
			"label": "Contractor Assignment",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"in_standard_filter": 1,
			"description": "Where the offers of the assignment rule stand. Needs a Person: book it with Book visit.",
		},
		{
			"fieldname": "assignment_note",
			"fieldtype": "Small Text",
			"label": "Assignment Note",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "eval:doc.assignment_note",
		},
		{
			"fieldname": "contractor_hours",
			"fieldtype": "Float",
			"precision": "2",
			"label": "Contractor Hours",
			"depends_on": "eval:doc.contractor",
			"description": "The hours the contractor was on site. Written by Finish in Field Service, which a company app may "
			"turn off (`hub_erp_hide_contractor_hours`).",
		},
		{
			"fieldname": "other_parts_used",
			"fieldtype": "Small Text",
			"label": "Other Parts Used",
			"depends_on": "eval:doc.contractor",
			"description": "The parts the contractor used that are not on the Warranty Claim, in its own words.",
		},
		{
			"fieldname": "customer_not_present",
			"fieldtype": "Check",
			"label": "Customer Not Present",
			"depends_on": "eval:doc.contractor",
			"description": "The customer was not there to sign, so the visit has no signature.",
		},
		{
			"fieldname": "not_present_reason",
			"fieldtype": "Small Text",
			"label": "Not Present Reason",
			"depends_on": "eval:doc.customer_not_present",
		},
		{
			"fieldname": "contractor_email",
			"fieldtype": "Data",
			"options": "Email",
			"label": "Contractor Email",
			"fetch_from": "contractor.email_id",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "eval:doc.contractor_email",
			"description": 'The contractor\'s email, for the Notifications "Result sent back" and "Result approved".',
		},
		{
			"fieldname": "review_note",
			"fieldtype": "Small Text",
			"label": "Review Note",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "eval:doc.review_note",
			"description": "Why the office sent the contractor's result back. The contractor reads it in Field Service.",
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
			"fieldname": settings.MODEL_SKILL_IMPORTANCE,
			"fieldtype": "Select",
			"options": "\n".join(IMPORTANCES),
			"label": "A Visit Needs Its Item's Skills As",
			"default": settings.DEFAULT_MODEL_SKILL_IMPORTANCE,
			"description": "The skills of a visit's Item are added to its Required Skills with this importance.",
		},
	]


def customer_fields() -> list[dict]:
	return [
		{
			"fieldname": "preferred_contractors_section",
			"fieldtype": "Section Break",
			"label": "Preferred Contractors",
		},
		{
			"fieldname": "preferred_contractors",
			"fieldtype": "Table",
			"options": "Preferred Contractor",
			"label": "Preferred Contractors",
			"description": "The contractors this customer wants its visits to go to first, 1 first. A row with "
			"an area holds only for a visit in it.",
		},
	]
