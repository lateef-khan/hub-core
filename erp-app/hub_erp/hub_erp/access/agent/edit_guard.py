# License: MIT
"""The agent edit guard.

A Workflow state's "Only Allow Edit For" is checked only in the browser: Frappe's server does not read it.
So an agent that calls the API could change a record a person has accepted. This closes that for the agent. On
save, a user with the `Hub Agent` role may change a record that has a Workflow only when its current state
names one of their roles as an editor. A record with no state yet counts as the Workflow's first state, as it
does for Frappe's own checks. A person's save is not touched.
"""

import frappe
from frappe import _

from hub_erp.access.hub_roles import AGENT_ROLE


def refuse_agent_edit(doc, method=None) -> None:
	"""The `doc_events` "*" `validate` hook."""
	if doc.is_new():
		return
	roles = set(frappe.get_roles())
	if AGENT_ROLE not in roles:
		return
	workflow_name = doc.meta.get_workflow()
	if not workflow_name:
		return
	workflow = frappe.get_cached_doc("Workflow", workflow_name)
	state = frappe.db.get_value(doc.doctype, doc.name, workflow.workflow_state_field)
	state = state or workflow.states[0].state
	editors = {row.allow_edit for row in workflow.states if row.state == state}
	if not editors & roles:
		frappe.throw(
			_("{0} is {1}: a person decides what changes now. Add a comment instead.").format(
				doc.name, frappe.bold(state)
			),
			frappe.PermissionError,
		)
