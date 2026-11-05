# License: MIT
"""The Assignment Rule that sends each Needs a Person visit to a dispatcher, made once by `service/apply.py` (`seed_service`).

A visit lands on the Needs a Person list when no contractor takes it (`offers.needs_person`). This is Frappe's own Assignment
Rule on Task, so the visit then sits in a dispatcher's ToDo and in "Assigned To Me", and Frappe sends the assignment email and
the bell. When the visit leaves Needs a Person, the rule's close condition closes the ToDo.

The rule is made on the first run only, turned off and with no dispatcher in it: a company adds its dispatcher users to the rule
in the Assignment Rule list and turns it on. A rule the company edited, renamed or deleted is never made or changed again.
"""

import frappe
from frappe.automation.doctype.assignment_rule import assignment_rule

from hub_erp.service.contractors.custom_fields import NEEDS_PERSON

RULE = "Assignment Rule"
RULE_NAME = "Visits that need a person"
RULE_MADE = "hub_erp_dispatcher_assignment_rule_made"
# Frappe evaluates both conditions with the visit's fields as the names, so a field is written bare.
ASSIGN_CONDITION = f'assignment_status == "{NEEDS_PERSON}"'
# Frappe closes every ToDo of a Task the close condition holds for, so it holds only for a visit (`offers.VISIT_LINKS`).
CLOSE_CONDITION = f'(warranty_claim or maintenance_schedule_detail) and assignment_status != "{NEEDS_PERSON}"'
# Frappe renders it with the visit's fields as the names, and it is the text of the dispatcher's ToDo and of the email.
DESCRIPTION = "Needs a Person: {{ subject }}.{% if assignment_note %} {{ assignment_note }}{% endif %}"
# Frappe refuses a rule that runs on no day.
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def apply_dispatcher_rule() -> list[str]:
	"""Runs after the DocTypes are synced. Returns what it made, or an empty list."""
	if frappe.db.get_default(RULE_MADE):
		return []

	made = []
	if not frappe.db.exists(RULE, RULE_NAME):
		frappe.get_doc(
			{
				"doctype": RULE,
				"name": RULE_NAME,
				"document_type": "Task",
				"rule": "Round Robin",
				"disabled": 1,
				"assign_condition": ASSIGN_CONDITION,
				"close_condition": CLOSE_CONDITION,
				"description": DESCRIPTION,
				"assignment_days": [{"day": day} for day in DAYS],
			}
		).insert()
		made.append(RULE_NAME)

	frappe.db.set_default(RULE_MADE, "1")

	return made


def run_dispatcher_rule(visit) -> None:
	"""Runs Frappe's Assignment Rules on the visit, after its Contractor Assignment is written. Frappe runs them on a save, and
	the app writes that field without one. A rule that fails is logged: the contractor's answer or the office's booking that
	changed the visit stands."""
	try:
		assignment_rule.apply(doc=visit)
	except Exception:  # noqa: BLE001 - see the docstring
		frappe.log_error(title=f"Assignment Rules could not run on visit {visit.name}")
