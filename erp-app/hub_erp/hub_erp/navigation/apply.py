# License: MIT
"""Puts the Hub ERP screens in the ERP's own sidebars, on every install and migrate of hub_erp (`hooks.py`).

The framework version 16 builds each module's sidebar in layers: what the app ships, then the site's layer, then each user's. A
Hub ERP row goes in the site's layer (`Custom Sidebar` with no user), the same layer the sidebar editor writes
to. The ERP's own rows are never copied or changed, so an ERP upgrade reaches the site as it always did.

A row the site's layer already holds is left where it is, hidden or moved, so a second run writes nothing and a
person's own arrangement stays. The rows and their places are in `placements.py`.

A row in that layer that the sidebar editor or a placement added (`added`) and whose DocType, Page, Report or Workspace the site
no longer has is taken out, every time. It opens nothing, so no company or person loses a working row, and a screen Hub
ERP stops shipping leaves the sidebar the same way it came in.
"""

import json
from collections.abc import Callable

import frappe

from hub_erp.navigation.placements import PLACEMENTS, Placement

CUSTOM_SIDEBAR = "Custom Sidebar"
SECTION_BREAK = "Section Break"
OPENED_BY_NAME = ("DocType", "Page", "Report", "Workspace")


def apply_navigation() -> list[str]:
	"""Returns "<module>: <screen>" for each row it added. A site on a framework without the sidebar layers, or
	without one of the modules, is left alone."""
	if not frappe.db.exists("DocType", CUSTOM_SIDEBAR):
		return []
	added: list[str] = []
	for module, placements in PLACEMENTS.items():
		if frappe.db.exists("Module Def", module):
			added += [f"{module}: {label}" for label in place(module, placements)]
	return added


def place(module: str, placements: tuple[Placement, ...]) -> list[str]:
	"""Takes the dead rows out of the site's layer of `module`'s sidebar, adds each missing row of `placements`, and
	saves it once if anything changed. Returns the labels of the rows it added."""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_site_sidebar_layer, save_site_sidebar

	arrangement = get_site_sidebar_layer(module)
	dropped = drop_dead_rows(arrangement, frappe.db.exists)
	added = insert_missing(arrangement, placements)
	if added or dropped:
		save_site_sidebar(module, json.dumps(arrangement))
	return added


def drop_dead_rows(arrangement: list[dict], exists: Callable[[str, str], object]) -> list[str]:
	"""Takes out, in place, each added row whose target `exists(link_type, link_to)` says the site no longer has. A row
	of the ERP's own layer, a row that opens an address, and a row whose target is there stay. Returns the labels of
	the rows it took out."""
	dead = [
		row
		for row in arrangement
		if row.get("type") == "Link"
		and row.get("added")
		and row.get("link_type") in OPENED_BY_NAME
		and row.get("link_to")
		and not exists(row["link_type"], row["link_to"])
	]
	arrangement[:] = [row for row in arrangement if not any(row is gone for gone in dead)]
	return [row.get("label") or row["link_to"] for row in dead]


def insert_missing(arrangement: list[dict], placements: tuple[Placement, ...]) -> list[str]:
	"""Inserts the rows `arrangement` does not hold, in place. Returns their labels."""
	added: list[str] = []
	for placement in placements:
		held = {(row.get("link_type"), row.get("link_to")) for row in arrangement if row.get("link_to")}
		new_rows = [row for row in placement.rows if (row.link_type, row.link_to) not in held]
		if not new_rows:
			continue
		at = position_after(arrangement, placement)
		for offset, row in enumerate(new_rows):
			arrangement.insert(
				at + offset,
				{
					"type": "Link",
					"label": row.label,
					"link_type": row.link_type,
					"link_to": row.link_to,
					"icon": row.icon,
					"child": int(placement.child),
					"added": 1,
					"hidden": 0,
				},
			)
		added += [row.label for row in new_rows]
	return added


def position_after(arrangement: list[dict], placement: Placement) -> int:
	"""The index right after the row the placement names, or the end when there is none."""
	for index, row in enumerate(arrangement):
		if (
			row.get("type") != SECTION_BREAK
			and row.get("link_type") == placement.after_type
			and row.get("link_to") == placement.after_to
		):
			return index + 1
	return len(arrangement)
