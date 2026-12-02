# License: MIT
"""The Assignment Rule that sends each Needs a Person visit to a dispatcher, made once by `service/apply.py` (`seed_service`).

A visit lands on the Needs a Person list when no contractor takes it (`offers.needs_person`). This is the framework's own Assignment
Rule on Task, so the visit then sits in a dispatcher's ToDo and in "Assigned To Me", and the framework sends the assignment email and
the bell.

The framework never runs this rule on a save, and it stays turned off: a rule that is on closes every ToDo of a visit that is not in
Needs a Person, the technician's too, and reopens every ToDo of any other Task. The app runs the rule itself instead. When a
visit goes to Needs a Person it calls the rule's own `do_assignment`, which picks the dispatcher and makes the ToDo. When the
visit is anything else, it closes the ToDos of that rule and no other. `refuse_enabling` stops anyone turning the rule on.

The rule is made on the first run only, turned off and with no dispatcher in it: a company adds its dispatcher users to the
rule in the Assignment Rule list and leaves it turned off. The rule having a user is what turns the hand-off on. A rule the
company edited, renamed or deleted is never made or changed again.
"""

import frappe
from frappe import _

from hub_erp.service.contractors.custom_fields import NEEDS_PERSON

RULE = "Assignment Rule"
RULE_NAME = "Visits that need a person"
RULE_MADE = "hub_erp_dispatcher_assignment_rule_made"
# The framework requires one. It never runs, since the rule is off.
ASSIGN_CONDITION = f'assignment_status == "{NEEDS_PERSON}"'
# The framework renders it with the visit's fields as the names, and it is the text of the dispatcher's ToDo and of the email.
DESCRIPTION = "Needs a Person: {{ subject }}.{% if assignment_note %} {{ assignment_note }}{% endif %}"
# The framework refuses a rule that runs on no day.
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
				"description": DESCRIPTION,
				"assignment_days": [{"day": day} for day in DAYS],
			}
		).insert()
		made.append(RULE_NAME)

	frappe.db.set_default(RULE_MADE, "1")

	return made


def run_dispatcher_rule(visit) -> None:
	"""Runs after the visit's Contractor Assignment is written without a save: a visit that needs a person goes to a
	dispatcher, and any other visit has the rule's ToDo closed. A hand-off that fails is logged: the contractor's answer or the
	office's booking that changed the visit stands."""
	if visit.assignment_status == NEEDS_PERSON:
		hand_to_dispatcher(visit)
	else:
		close_dispatcher_todos(visit)


def hand_to_dispatcher(visit) -> None:
	"""The framework's `do_assignment` does not look at `disabled`. It picks the dispatcher, makes the ToDo and sends the email."""
	if not frappe.db.exists(RULE, RULE_NAME):
		return

	rule = frappe.get_doc(RULE, RULE_NAME)
	# No dispatcher in the rule is how a company leaves the hand-off off. The framework's round robin fails on an empty list.
	if not rule.users:
		return

	try:
		rule.do_assignment(visit.as_dict())
	except Exception:  # noqa: BLE001 - see `run_dispatcher_rule`
		frappe.log_error(title=f"The dispatcher rule could not run on visit {visit.name}")


def close_dispatcher_todos(visit) -> None:
	"""Closes the open ToDos of the visit that the rule made. A technician's ToDo, or one a person made, stays as it is."""
	todos = frappe.get_all(
		"ToDo",
		filters={
			"reference_type": "Task",
			"reference_name": visit.name,
			"assignment_rule": RULE_NAME,
			"status": "Open",
		},
		pluck="name",
	)

	for name in todos:
		todo = frappe.get_doc("ToDo", name)
		todo.status = "Closed"
		todo.save(ignore_permissions=True)


def refuse_enabling(rule, method=None) -> None:
	"""Assignment Rule `validate`: the rule this app made stays turned off. The framework would run it on every save of every Task."""
	if rule.name == RULE_NAME and not rule.disabled:
		frappe.throw(
			_(
				"Hub Core runs the rule {0} itself, so keep it turned off. The ERP would run it on every save of every Task, "
				"close the ToDos of a technician and open again the ToDos a person closed. Add dispatchers to the rule: the "
				"visit goes to one of them as soon as the rule has a user."
			).format(RULE_NAME)
		)
