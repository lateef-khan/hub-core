# License: MIT
"""The review Workflows of Warranty Claim and Task: where an AI agent's draft waits for a person.

An AI agent is a user of its own (`ai_agents/identity.py`). A record that cannot be submitted has no Submit for the
agent to be refused, so it gets a Workflow. The framework puts every new record in "Proposed", and only a reviewer's role can
move it out (the framework checks the transition's role on every save and on `apply_workflow`). An agent's role is none of
those roles, so it can never accept a record, its own or anyone's. Transitions allow self approval, so a person can
accept any draft: the gate is the role, not who typed it.

A record a person makes is accepted as it is made (`start_accepted`, the `after_insert` hook): only an agent's
drafts wait in "Proposed" for a person. The framework refuses a new record in any state but the first, so the hook moves
it right after the insert, as the first save of the Workflow does for the records that were there before.

The ERP's own `status` fields are not touched: a state sets no `status`, and each state names only the roles
that edit in it (Workflow "Only Allow Edit For"). The Workflow does
not override the status either (`override_status`), so a list and a form show the real status; the screens say
"Proposed" only while a draft waits (`warranty_claim_list.js`, `task_list.js`).

The Workflows are setup data, made once for a DocType that has none. A company changes them in the Workflow
form, and a second run does not put them back. One that already has a Workflow of its own keeps it. The reviewers are
rows of the role choices table (`access/choices.py`): a later change of a row does not reach a Workflow made already.
A Workflow is made by site setup (`site_setup/run.py`) or a migrate, not while hub_erp installs: the company app that replaces the rows installs after
hub_erp. A reviewers' role the site lacks gets no row; a Workflow none of whose roles is there waits for a later run.
"""

from dataclasses import dataclass

import frappe

from hub_erp.access.choices import CLAIM_REVIEWERS, VISIT_REVIEWERS, roles_for
from hub_erp.ai_agents.identity import agent_of
from hub_erp.shared.ensure_document import ensure_document

PROPOSED = "Proposed"
ACTION = "Approve"
STATE_FIELD = "workflow_state"


@dataclass(frozen=True)
class ReviewWorkflow:
	"""`reviewers` is the key of the table's row whose roles edit and accept a draft."""

	document_type: str
	accepted_state: str
	reviewers: str


WORKFLOWS = (
	ReviewWorkflow("Warranty Claim", "Open", CLAIM_REVIEWERS),
	ReviewWorkflow("Task", "Scheduled", VISIT_REVIEWERS),
)


ACCEPTED_STATE = {spec.document_type: spec.accepted_state for spec in WORKFLOWS}


def workflow_name(document_type: str) -> str:
	return f"{document_type} Review"


def start_accepted(doc, method=None) -> None:
	"""The `after_insert` hook of Warranty Claim and Task: a record a person made leaves "Proposed" at once. An AI
	agent's stays. A company that replaced the Workflow with its own keeps its own first state."""
	if agent_of(frappe.session.user) or doc.get(STATE_FIELD) != PROPOSED:
		return
	if doc.meta.get_workflow() != workflow_name(doc.doctype):
		return
	doc.db_set(STATE_FIELD, ACCEPTED_STATE[doc.doctype], update_modified=False)


def apply_workflows() -> list[str]:
	"""Makes each Workflow that its DocType lacks. Returns the DocTypes it made one for."""
	if frappe.flags.in_install:
		return []

	made = []
	for spec in WORKFLOWS:
		if not frappe.db.exists("DocType", spec.document_type):
			continue
		if frappe.db.exists("Workflow", {"document_type": spec.document_type}):
			continue

		reviewers = [role for role in roles_for(spec.reviewers) if frappe.db.exists("Role", role)]
		if not reviewers:
			continue

		make_workflow(spec, reviewers)
		made.append(spec.document_type)
	return made


def make_workflow(spec: ReviewWorkflow, reviewers: list[str]) -> None:
	for state in (PROPOSED, spec.accepted_state):
		ensure_document("Workflow State", state, {"workflow_state_name": state})
	ensure_document("Workflow Action Master", ACTION, {"workflow_action_name": ACTION})
	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": workflow_name(spec.document_type),
			"document_type": spec.document_type,
			"is_active": 1,
			"workflow_state_field": STATE_FIELD,
			"override_status": 1,
			"send_email_alert": 0,
			"states": [
				{"state": state, "doc_status": "0", "allow_edit": role}
				for state in (PROPOSED, spec.accepted_state)
				for role in reviewers
			],
			"transitions": [
				{
					"state": PROPOSED,
					"action": ACTION,
					"next_state": spec.accepted_state,
					"allowed": role,
					"allow_self_approval": 1,
				}
				for role in reviewers
			],
		}
	).insert()
	# The framework puts every record that was there before into the first state. Those were made by people.
	frappe.db.set_value(
		spec.document_type, {STATE_FIELD: PROPOSED}, STATE_FIELD, spec.accepted_state, update_modified=False
	)
