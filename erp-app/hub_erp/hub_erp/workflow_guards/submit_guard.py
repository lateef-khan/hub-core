# License: MIT
"""Submit only through the Workflow: the `doc_events` "*" `before_submit` hook.

The framework checks a Workflow when a record's state changes. A plain Submit (the form's Submit, `frappe.client.submit`,
`Document.submit()`) leaves the state as it is, so that check passes, and then the framework moves the record to the first
submitted state of the Workflow (`set_workflow_state_on_action`). So a record waiting for approval could be submitted
around it.

When the record's active Workflow has "Submit only through the Workflow" ticked, every Submit is taken as one of the
Workflow's transitions from the saved state: into the submitted state the record names (the Workflow's button,
`apply_workflow`, or a call that sets the state itself), or else into any submitted state. It is the first that this
user may take (role, condition, self approval), with the condition run on the record being submitted, not the saved
one that the framework's own check reads. None open: refused. A plain Submit gets that transition's state and Update Field
here, as if the user had pressed its button; the framework then checks the move as it checks any state change. A record
inserted already submitted is checked from the first state, but its state is left for the framework to set, as the framework
refuses a new record whose state is not the first one.

Code that submits with `ignore_permissions` (a web shop order, a job) is held to the condition only, and the state
is left for the framework to set as before, so code that never took a role keeps working when the condition holds.

A plain Submit taken this way does not run the transition's Transition Tasks: those run only from `apply_workflow`.
"""

import frappe
from frappe import _
from frappe.model.workflow import (
	evaluate_workflow_value,
	get_workflow,
	has_approval_access,
	is_transition_condition_satisfied,
)

from hub_erp.workflow_guards.custom_fields import SUBMIT_ONLY_THROUGH_WORKFLOW

SUBMITTED = "1"


def refuse_skipped_submit(doc, method=None) -> None:
	workflow_name = doc.meta.get_workflow()
	if not workflow_name:
		return

	workflow = get_workflow(doc.doctype)
	if not workflow.get(SUBMIT_ONLY_THROUGH_WORKFLOW):
		return

	field = workflow.workflow_state_field
	saved = _saved_state(doc, workflow)
	submitted = {row.state for row in workflow.states if row.doc_status == SUBMITTED}
	named = doc.get(field) in submitted and doc.get(field) != saved
	targets = {doc.get(field)} if named else submitted

	system = bool(doc.flags.ignore_permissions)
	step = _open_submit(doc, workflow, saved, targets, system)
	if not step:
		frappe.throw(
			_("{0} is {1}: use the Workflow's actions. No Submit is open to you from this state.").format(
				doc.name, frappe.bold(saved)
			),
			frappe.ValidationError,
		)

	if not named and not system and doc.get_doc_before_save():
		doc.set(field, step.next_state)
		_set_update_field(doc, workflow, step.next_state)


def _saved_state(doc, workflow) -> str:
	"""The state the record has in the database. A record not saved yet, or saved before the Workflow, is in the first
	state, as the framework's own checks count it."""
	before = doc.get_doc_before_save()
	state = before.get(workflow.workflow_state_field) if before else None
	return state or workflow.states[0].state


def _open_submit(doc, workflow, saved: str, targets: set[str], system: bool):
	roles = set(frappe.get_roles())
	for step in workflow.transitions:
		if step.state != saved or step.next_state not in targets:
			continue
		if not system and step.allowed not in roles:
			continue
		if not is_transition_condition_satisfied(step, doc):
			continue
		if not system and not has_approval_access(frappe.session.user, doc, step):
			continue
		return step
	return None


def _set_update_field(doc, workflow, state: str) -> None:
	"""What `apply_workflow` sets on entering the state: the state's Update Field."""
	for row in workflow.states:
		if row.state == state and row.update_field:
			doc.set(
				row.update_field, evaluate_workflow_value(row.update_value, row.evaluate_as_expression, doc)
			)
			return
