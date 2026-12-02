# License: MIT
"""Lets a person accept the Warranty Claim or Task they made, and shows the real status in the title.

The review Workflows were made with Allow Self Approval off and Don't Override Status off. A person who typed a
claim could not press Approve (the button showed, then refused), and a Closed claim still read "Proposed" because
the Workflow's state replaced the status in the title. An AI agent is not affected: it has none of the roles that
move a record out of "Proposed".

It changes only the two Workflows this app made ("Warranty Claim Review", "Task Review") and only the Approve
transitions out of "Proposed". A company that wants self approval off again unticks it after this runs once;
the framework's Patch Log keeps it from running again.
"""

import frappe

from hub_erp.service.review.workflows import ACTION, PROPOSED, WORKFLOWS

WORKFLOW = "Workflow"


def execute():
	for spec in WORKFLOWS:
		name = f"{spec.document_type} Review"
		if not frappe.db.exists(WORKFLOW, {"name": name, "document_type": spec.document_type}):
			continue
		workflow = frappe.get_doc(WORKFLOW, name)
		workflow.override_status = 1
		for transition in workflow.transitions:
			if transition.state == PROPOSED and transition.action == ACTION:
				transition.allow_self_approval = 1
		workflow.save(ignore_permissions=True)
