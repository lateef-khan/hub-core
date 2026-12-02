# License: MIT
"""The two boxes on the framework's Workflow that turn the guards on, made on every install and migrate.

- `submit_only_through_workflow` "Submit only through the Workflow": a plain Submit (the form's Submit, the REST API)
  is taken as one of the Workflow's Submit transitions, or refused (`submit_guard.py`).
- `enforce_allow_edit` "Enforce Only Allow Edit For on the server": a user who may not edit the record's state may
  change only its state (`edit_guard.py`).

Both are off on every Workflow, so a Workflow nobody ticks works as the framework made it. The framework's `create_custom_fields`
makes a field that is missing and brings one that is there back to this declaration, so a second run changes nothing.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after

WORKFLOW = "Workflow"
SUBMIT_ONLY_THROUGH_WORKFLOW = "submit_only_through_workflow"
ENFORCE_ALLOW_EDIT = "enforce_allow_edit"


def apply_custom_fields() -> None:
	create_custom_fields({WORKFLOW: after(workflow_fields(), "enable_action_confirmation")})


def workflow_fields() -> list[dict]:
	return [
		{
			"fieldname": SUBMIT_ONLY_THROUGH_WORKFLOW,
			"fieldtype": "Check",
			"label": "Submit only through the Workflow",
			"description": "A Submit from the form or the API must be one of this Workflow's Submit transitions "
			"that the user may take. If none is open, the Submit is refused. Without this box, "
			"a plain Submit can skip the Workflow.",
		},
		{
			"fieldname": ENFORCE_ALLOW_EDIT,
			"fieldtype": "Check",
			"label": "Enforce Only Allow Edit For on the server",
			"description": "A user without the state's Only Allow Edit For role may change only the state. "
			"Without this box, only the browser checks that role, so an API call could change the record.",
		},
	]
