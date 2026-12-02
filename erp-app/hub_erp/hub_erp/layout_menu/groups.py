# License: MIT
"""Submenus in a list's layout menu, for any DocType. An installed app lists, in its hooks.py, a function for each DocType
whose saved layouts it wants grouped:

	layout_menu_groups = {"Sales Order": "hub_erp.shipping.layouts.point_tab_groups"}

The function takes nothing and returns the groups, in menu order. A group is `{"label": ..., "layouts": [{"name": ...,
"label": ...}]}`: `label` is the submenu's row, and each layout is a saved layout (a List Filter) of the DocType, by its
`name` (its name in the menu) and the `label` its row shows inside the submenu. A function says which layouts belong
together from the records its app keeps, not from the layouts' names. A layout it does not name stays where the framework puts it.

`public/js/layout_menu_groups.js` asks `layout_menu_groups` for the DocType of the open list, only when the boot lists
the DocType (`extend_boot`). The call runs only the functions the hooks list for that DocType, never a path from the
client. A failed call leaves the menu as the framework builds it.
"""

import frappe

HOOK = "layout_menu_groups"
BOOT_KEY = "layout_menu_group_doctypes"


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: the DocTypes whose layout menu has groups, so the client asks for no other."""
	bootinfo[BOOT_KEY] = sorted(frappe.get_hooks(HOOK))


@frappe.whitelist()
def layout_menu_groups(doctype: str) -> list[dict]:
	"""The groups of the DocType's layout menu: those of every function the installed apps list for it, in install order."""
	paths = (frappe.get_hooks(HOOK) or {}).get(doctype)
	if not paths:
		return []

	frappe.has_permission(doctype, throw=True)

	return [found for path in paths for found in frappe.get_attr(path)()]
