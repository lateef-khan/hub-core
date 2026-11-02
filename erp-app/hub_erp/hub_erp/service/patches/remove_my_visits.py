# License: MIT
"""Takes "My visits" out of a site that had it, now that Field Service (`/field-service`) is where a technician works.

Three things of the old Desk page stay on a site after the app stops shipping it: the Page record `my-visits`, its row in the
Quality sidebar (`navigation/placements.py` put it there), and the "My visits" quick list of the Service Desk Workspace
(`service/desk/workspace.py` made it once). Each goes, with no redirect: an old `/desk/my-visits` link is gone. A Workspace
the company deleted, or a sidebar it arranged without the row, is left as it is.
"""

import json

import frappe

from hub_erp.navigation.placements import QUALITY
from hub_erp.service.desk.workspace import WORKSPACE

PAGE = "my-visits"
QUICK_LIST = "My visits"
CUSTOM_SIDEBAR = "Custom Sidebar"


def execute():
	frappe.delete_doc("Page", PAGE, force=True, ignore_permissions=True, ignore_missing=True)
	remove_sidebar_row()
	remove_quick_list()


def remove_sidebar_row() -> None:
	if not frappe.db.exists("DocType", CUSTOM_SIDEBAR) or not frappe.db.exists("Module Def", QUALITY):
		return
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_site_sidebar_layer, save_site_sidebar

	arrangement = get_site_sidebar_layer(QUALITY)
	kept = [row for row in arrangement if not (row.get("link_type") == "Page" and row.get("link_to") == PAGE)]
	if len(kept) != len(arrangement):
		save_site_sidebar(QUALITY, json.dumps(kept))


def remove_quick_list() -> None:
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	workspace = frappe.get_doc("Workspace", WORKSPACE)
	rows = [row for row in workspace.quick_lists if row.label != QUICK_LIST]
	blocks = json.loads(workspace.content or "[]")
	kept = without_list_block(blocks)
	if len(rows) == len(workspace.quick_lists) and len(kept) == len(blocks):
		return

	workspace.set("quick_lists", rows)
	workspace.content = json.dumps(kept)
	workspace.save(ignore_permissions=True)


def without_list_block(blocks: list[dict]) -> list[dict]:
	"""The layout without the block of the "My visits" quick list. A list that is left takes the whole row."""
	kept = [
		block
		for block in blocks
		if not (block.get("type") == "quick_list" and block["data"].get("quick_list_name") == QUICK_LIST)
	]
	if len(kept) == len(blocks):
		return blocks

	lists = [block for block in kept if block.get("type") == "quick_list"]
	if len(lists) == 1:
		lists[0] = {**lists[0], "data": {**lists[0]["data"], "col": 12}}
		return [lists[0] if block.get("type") == "quick_list" else block for block in kept]

	return kept
