# License: MIT
"""Adds the "Plans to finish" shortcut to the Service Desk Workspace of a site that made it before the shortcut came.

The Workspace is setup data, made once (`service/desk/workspace.py`), so this adds the one shortcut, after "Installed
base", when the Workspace is there and holds no shortcut to Warranty Coverage. A company that deleted the Workspace, or
took the shortcut out of its layout, is not put back; Frappe's Patch Log keeps it from running again.
"""

import json

import frappe

from hub_erp.service.desk.workspace import PLANS_TO_FINISH, WORKSPACE
from hub_erp.service.patches.add_customer_360_shortcut import with_block

AFTER = "Installed base"


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	workspace = frappe.get_doc("Workspace", WORKSPACE)
	if any(row.link_to == PLANS_TO_FINISH["link_to"] for row in workspace.shortcuts):
		return
	workspace.append("shortcuts", PLANS_TO_FINISH)
	workspace.content = json.dumps(
		with_block(
			json.loads(workspace.content or "[]"), PLANS_TO_FINISH["label"], AFTER, "shortcut-plans-to-finish"
		)
	)
	workspace.save(ignore_permissions=True)
