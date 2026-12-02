# License: MIT
"""Puts the Hub ERP screens in the ERP's own sidebars, on every install and migrate of hub_erp (`hooks.py`).

The framework version 16 builds each module's sidebar in layers: what the app ships, then the site's layer, then each user's. A
Hub ERP row goes in the site's layer (`Custom Sidebar` with no user), the same layer the sidebar editor writes
to. The ERP's own rows are never copied or changed, so an ERP upgrade reaches the site as it always did.

A row the site's layer already holds is left where it is, hidden or moved, so a second run writes nothing and a
person's own arrangement stays. The rows and their places are in `placements.py`.
"""

import json

import frappe

from hub_erp.navigation.placements import PLACEMENTS, Placement

CUSTOM_SIDEBAR = "Custom Sidebar"
SECTION_BREAK = "Section Break"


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
	"""Adds each missing row of `placements` to the site's layer of `module`'s sidebar and saves it once.
	Returns the labels of the rows it added."""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_site_sidebar_layer, save_site_sidebar

	arrangement = get_site_sidebar_layer(module)
	added = insert_missing(arrangement, placements)
	if added:
		save_site_sidebar(module, json.dumps(arrangement))
	return added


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
