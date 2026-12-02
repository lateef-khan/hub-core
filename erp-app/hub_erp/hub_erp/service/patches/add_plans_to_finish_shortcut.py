# License: MIT
"""Adds the "Plans to finish" shortcut to the Service Desk Workspace of a site that made it before the shortcut came.

The Workspace is setup data, made once (`service/desk/workspace.py`), so this adds the one shortcut, after "Installed
base", when the Workspace is there and holds no shortcut to Warranty Coverage. A company that deleted the Workspace, or
took the shortcut out of its layout, is not put back; the framework's Patch Log keeps it from running again.
"""

import json

import frappe

from hub_erp.service.desk.workspace import PLANS_TO_FINISH, WORKSPACE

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


def with_block(blocks: list[dict], label: str, after: str, block_id: str) -> list[dict]:
	"""The layout with a shortcut block `block_id` for `label` after the shortcut block of `after`; unchanged when the
	layout has no such block, since the company arranged it by hand."""
	for index, block in enumerate(blocks):
		if block.get("type") == "shortcut" and block["data"].get("shortcut_name") == after:
			new = {
				"id": block_id,
				"type": "shortcut",
				"data": {**block["data"], "shortcut_name": label},
			}
			return [*blocks[: index + 1], new, *blocks[index + 1 :]]
	return blocks
