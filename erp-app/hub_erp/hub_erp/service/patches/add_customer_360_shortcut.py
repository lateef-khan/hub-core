# License: MIT
"""Adds the Customer 360 shortcut to the Service Desk Workspace of a site that made it before the page came.

The Workspace is setup data, made once (`service/desk/workspace.py`), so a site that has it never gets a shortcut added
to the list there. This adds the one, beside "Find a customer", when the Workspace is there and holds no shortcut to
the page. A company that deleted the Workspace, or took the shortcut out of its layout, is not put back; Frappe's
Patch Log keeps it from running again.
"""

import json

import frappe

from hub_erp.service.desk.workspace import CUSTOMER_360, SHORTCUTS, WORKSPACE

AFTER = "Find a customer"


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	workspace = frappe.get_doc("Workspace", WORKSPACE)
	if any(row.link_to == CUSTOMER_360 for row in workspace.shortcuts):
		return
	row = next(row for row in SHORTCUTS if row["link_to"] == CUSTOMER_360)
	workspace.append("shortcuts", row)
	workspace.content = json.dumps(
		with_block(json.loads(workspace.content or "[]"), row["label"], AFTER, "shortcut-customer-360")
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
