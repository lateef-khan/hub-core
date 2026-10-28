# License: MIT
"""Adds the "Visits that need a person" shortcut to the Service Desk Workspace of a site that made it before the
shortcut came.

The Workspace is setup data, made once (`service/desk/workspace.py`), so this adds the one shortcut, after "Plans to
finish", when the Workspace is there and holds no shortcut of that label. A company that deleted the Workspace, or took
the shortcut out of its layout, is not put back; Frappe's Patch Log keeps it from running again.
"""

import json

import frappe

from hub_erp.service.desk.workspace import NEEDS_A_PERSON, PLANS_TO_FINISH, WORKSPACE
from hub_erp.service.patches.add_customer_360_shortcut import with_block


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	workspace = frappe.get_doc("Workspace", WORKSPACE)
	if any(row.label == NEEDS_A_PERSON["label"] for row in workspace.shortcuts):
		return
	workspace.append("shortcuts", NEEDS_A_PERSON)
	workspace.content = json.dumps(
		with_block(
			json.loads(workspace.content or "[]"),
			NEEDS_A_PERSON["label"],
			PLANS_TO_FINISH["label"],
			"shortcut-needs-a-person",
		)
	)
	workspace.save(ignore_permissions=True)
