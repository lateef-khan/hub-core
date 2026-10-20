# License: MIT
"""Compare two BOMs, and find the previous version of one.

ERPNext's `get_bom_diff(bom1, bom2)` (the BOM Comparison Tool's call) reads both BOMs and says what changed
from `bom1` to `bom2`: lines only `bom2` has (`added`), lines only `bom1` has (`removed`), lines in both whose
fields differ (`row_changed`, with the fields) and the fields of the BOM itself (`changed`). It matches lines on
`item_code`: each line of `bom2` is diffed with the last line of `bom1` that has its part, and `row_changed`
gives the line's place in `bom2`. The grid asks for it with the older BOM as
`bom1` and the chosen BOM as `bom2`, then uses the two BOMs' own lines for the values: the diff's old and new
values are text formatted for the screen.

The previous version of a BOM is the same item's newest submitted BOM that was made before it (its `creation`):
ERPNext's BOM has no date field, and a site can rename a BOM, so the name's version number is not used.
"""

import frappe

from hub_erp.parts_explorer.types.comparison import Comparison

BOM = "BOM"
SUBMITTED = 1
# The diff names a table by its field on BOM: the lines are `items`.
LINES = "items"
# BOM fields that always differ between two BOMs, and say nothing about what changed.
SAME_ALWAYS = ("name",)
# The BOM Item field that the grid shows in a column of another name.
COLUMN_OF = {"bom_no": "bom"}


def read_diff(older: str, newer: str) -> dict:
	"""ERPNext's own diff, from `older` to `newer`. It throws when they are the same BOM, and checks that the user may read both."""
	return frappe.get_attr("erpnext.manufacturing.doctype.bom.bom.get_bom_diff")(older, newer)


def compare(diff: dict, older_lines: list[dict], newer_lines: list[dict]) -> Comparison:
	"""What `diff` says, for the BOM Item rows `older_lines` and `newer_lines` (as `boms.read_lines` gives them)."""
	older_by_item = {line["item_code"]: line for line in older_lines}
	changed = {}
	for table, index, item_code, fields in diff["row_changed"]:
		if table == LINES:
			older, newer = older_by_item[item_code], newer_lines[index]
			changed[newer["name"]] = {
				COLUMN_OF.get(name, name): older.get(name) for name, _was, _now in fields
			}
	return Comparison(
		added=frozenset(line["name"] for table, line in diff["added"] if table == LINES),
		removed=frozenset(line["name"] for table, line in diff["removed"] if table == LINES),
		changed=changed,
		header=[(name, was, now) for name, was, now in diff["changed"] if name not in SAME_ALWAYS],
	)


def previous_version(bom: str) -> str:
	"""The same item's newest submitted BOM made before `bom`. Blank when `bom` is the first."""
	item, created = frappe.db.get_value(BOM, bom, ["item", "creation"])
	earlier = frappe.get_list(
		BOM,
		filters={"item": item, "docstatus": SUBMITTED, "name": ["!=", bom], "creation": ["<=", created]},
		fields=["name", "creation"],
		order_by="creation desc, name desc",
	)
	return pick_previous(earlier, bom, created)


def pick_previous(earlier: list[dict], bom: str, created) -> str:
	"""The first of `earlier` (newest first) that was made before `bom`: at the same moment, the one named before it."""
	for found in earlier:
		if (found["creation"], found["name"]) < (created, bom):
			return found["name"]
	return ""
