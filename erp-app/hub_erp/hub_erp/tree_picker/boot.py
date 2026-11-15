# License: MIT
"""The DocTypes that are trees, in the Desk's boot: the tree picker (public/js/tree_picker/) takes every Link field to one
of them. A DocType made a tree later shows in the next boot (the next page load)."""

import frappe

BOOT_KEY = "hub_tree_doctypes"


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook."""
	bootinfo[BOOT_KEY] = frappe.get_all(
		"DocType", filters={"is_tree": 1, "istable": 0}, pluck="name", order_by="name asc"
	)
