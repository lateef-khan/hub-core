# License: MIT
"""The rule type "Offer in Turn" of Frappe's Assignment Rule, made on every install and migrate with the service fields.

An "Offer in Turn" rule offers a record (any DocType) to one party at a time, with a time to reply, as an Assignment Offer.
Frappe gives the rule its header (DocType, priority, on/off, description, Assign Condition) and its list. This adds:

- The rule type itself: a Property Setter puts "Offer in Turn" after Frappe's own rule types. It is written again from
  Frappe's own list on each migrate, so a rule type a Frappe update adds is not hidden.
- The fields of the section "Offer in Turn" (`FIELDS`): who gets the offers, how they rank, the time to reply, what
  happens when no reply comes, how many offers, and the Assignment Rule that picks a person when no one takes it.
- Assign Condition and Assignment Days are not required of an offer rule (Property Setters). Frappe checks
  `mandatory_depends_on` in the browser only, so `offer_rule.OfferInTurn.validate` requires both of Frappe's own rules on
  the server, as Frappe's form does.

The contractors add their own fields to the same section (`service/contractors/custom_fields.py`).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from hub_erp.purchasing.custom_fields import after
from hub_erp.service.offer_rules.names import (
	A_PERSON,
	CANDIDATE_SOURCES,
	CONTRACTORS,
	NEXT_IN_TURN,
	OFFER_IN_TURN,
	PARTY_TYPES,
	RULE,
	STEP,
	SUPPLIER,
)

OFFER_ONLY = f'eval:doc.rule === "{OFFER_IN_TURN}"'
NOT_OFFER = f'eval:doc.rule !== "{OFFER_IN_TURN}"'
# Frappe's last field of the rule's "Assign To Users" section: the offer section follows it.
ANCHOR = "current_index"


def apply_offer_rule_fields() -> None:
	create_custom_fields({RULE: after(FIELDS, ANCHOR)}, update=True)
	add_rule_type()
	for fieldname in ("assign_condition", "assignment_days"):
		make_property_setter(RULE, fieldname, "reqd", "0", "Check", validate_fields_for_doctype=False)
		make_property_setter(
			RULE, fieldname, "mandatory_depends_on", NOT_OFFER, "Data", validate_fields_for_doctype=False
		)

	# The days and the close condition do nothing for an offer rule, so its form does not show them.
	for section in ("sb", "section_break_10"):
		make_property_setter(
			RULE, section, "depends_on", NOT_OFFER, "Data", validate_fields_for_doctype=False
		)

	frappe.clear_cache(doctype=RULE)


def add_rule_type() -> None:
	"""Frappe's own rule types, from its DocField row (what the DocType's JSON says), then "Offer in Turn"."""
	own = frappe.db.get_value("DocField", {"parent": RULE, "fieldname": "rule"}, "options") or ""
	options = rule_options(own)
	make_property_setter(RULE, "rule", "options", options, "Text", validate_fields_for_doctype=False)


def rule_options(own: str) -> str:
	types = [option for option in own.split("\n") if option and option != OFFER_IN_TURN]
	return "\n".join([*types, OFFER_IN_TURN])


FIELDS = [
	{
		"fieldname": "offer_section",
		"fieldtype": "Section Break",
		"label": "Offer in Turn",
		"depends_on": OFFER_ONLY,
		"description": (
			"Offers the record to one party at a time, as an Assignment Offer with Accept and Decline links and a time to "
			"reply. Frappe does not run this rule on a save; Hub Core runs it. The Assign Condition is optional here: blank "
			'holds for every record. Besides the record\'s own fields it can use value("Item", item_code, "brand") to read '
			'another record and is_under("Territory", territory, "West") for a tree.'
		),
	},
	{
		"fieldname": "offer_party_type",
		"fieldtype": "Select",
		"label": "Offer To",
		"options": "\n".join(PARTY_TYPES),
		"default": SUPPLIER,
		"mandatory_depends_on": OFFER_ONLY,
		"description": "Supplier: the contractors.",
	},
	{
		"fieldname": "offer_candidates",
		"fieldtype": "Select",
		"label": "Candidates",
		"options": "\n".join(CANDIDATE_SOURCES),
		"default": CONTRACTORS,
		"mandatory_depends_on": OFFER_ONLY,
		"description": "Contractors: every enabled Supplier in the contractor group of Support Settings.",
	},
	{
		"fieldname": "offer_party_field",
		"fieldtype": "Data",
		"label": "Record Field That Gets the Party",
		"read_only": 1,
		"description": "Set from Offer To: the field of the record an Accept writes the party in. For a contractor, the visit's Contractor.",
	},
	{
		"fieldname": "offer_by_itself",
		"fieldtype": "Check",
		"label": "Offer by Itself",
		"default": "0",
		"description": "Offer the record to the best-ranked party, one at a time. Off: a person books it (Book visit for a visit); the rule still ranks and gives the time to reply.",
	},
	{"fieldname": "offer_column_break", "fieldtype": "Column Break"},
	{
		"fieldname": "offer_reply_days",
		"fieldtype": "Float",
		"label": "Days to Reply",
		"default": "2",
		"non_negative": 1,
		"description": "An offer not accepted or declined in this time expires.",
	},
	{
		"fieldname": "offer_after_limit",
		"fieldtype": "Select",
		"label": "When No Reply Comes",
		"options": f"{NEXT_IN_TURN}\n{A_PERSON}",
		"default": NEXT_IN_TURN,
		"description": "Next in turn: the record is offered to the next party by itself. A person: it goes to a person.",
	},
	{
		"fieldname": "offer_max_offers",
		"fieldtype": "Int",
		"label": "Most Offers",
		"default": "3",
		"non_negative": 1,
		"description": "After this many parties were offered the record and none took it, it goes to a person.",
	},
	{
		"fieldname": "offer_person_rule",
		"fieldtype": "Link",
		"label": "Then a Person",
		"options": RULE,
		"description": (
			"When no one takes the record, this Assignment Rule (Round Robin, Load Balancing, Based on Field or Weighted "
			"Distribution, on the same DocType) picks the person and makes the ToDo. Keep that rule turned off: Hub Core runs "
			"it. Blank: a visit goes on the Needs a Person list, to the dispatcher rule."
		),
	},
	{
		"fieldname": "offer_steps_section",
		"fieldtype": "Section Break",
		"label": "Ranking",
		"depends_on": OFFER_ONLY,
	},
	{
		"fieldname": "offer_steps",
		"fieldtype": "Table",
		"label": "Ranking Steps",
		"options": STEP,
		"description": "The candidates rank by these steps, in this order, then by name. A step that is not here neither orders the list nor leaves anyone out. A new rule starts with every step.",
	},
]
