# License: MIT
"""The setup check of a Workflow with "Submit only through the Workflow" ticked (`hooks.py` `extend_doctype_class`).

With the box ticked, a record reaches a submitted state only through a transition, and the framework submits it as the user
who takes it. A role on such a transition without the Submit right on the DocType could press the button and only get
the framework's "not permitted" error, so the save of the Workflow is refused and names the roles. The framework's own checks of the
Workflow run first and are left as they are.
"""

import frappe
from frappe import _

from hub_erp.workflow_guards.custom_fields import SUBMIT_ONLY_THROUGH_WORKFLOW

SUBMITTED = "1"


class GuardedWorkflow:
	def validate(self):
		super().validate()
		if self.get(SUBMIT_ONLY_THROUGH_WORKFLOW):
			self.refuse_roles_without_submit()

	def refuse_roles_without_submit(self):
		submitted = {row.state for row in self.states if row.doc_status == SUBMITTED}
		may_submit = {
			perm.role
			for perm in frappe.get_meta(self.document_type).get("permissions")
			if perm.permlevel == 0 and perm.submit
		}

		missing = sorted(
			{row.allowed for row in self.transitions if row.next_state in submitted} - may_submit
		)
		if missing:
			frappe.throw(
				_(
					"{0} may take a transition into a submitted state but cannot submit {1}. Give the role the Submit "
					"right, or untick Submit only through the Workflow."
				).format(", ".join(missing), _(self.document_type))
			)
