# License: MIT
"""The DocTypes that are trees, in the Desk's boot: the tree picker (public/js/tree_picker/) takes every Link field to one
of them. A DocType made a tree later shows in the next boot (the next page load)."""

import frappe
from frappe.utils import cint

BOOT_KEY = "hub_tree_doctypes"


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook."""
	# A DocType-level Property Setter can turn "Is Tree" on or off without touching the DocType row (Hub Core makes Issue
	# Type a tree this way), so the row alone does not say. The framework's own `get_meta` applies the Property Setters, but one
	# call per DocType is too slow for the boot: two small reads give the same answer.
	setters = frappe.get_all(
		"Property Setter",
		filters={"doctype_or_field": "DocType", "property": "is_tree"},
		fields=["doc_type", "value"],
	)
	turned_on = [row.doc_type for row in setters if cint(row.value)]
	turned_off = {row.doc_type for row in setters if not cint(row.value)}

	or_filters = [["is_tree", "=", 1]]
	if turned_on:
		or_filters.append(["name", "in", turned_on])

	candidates = frappe.get_all("DocType", filters={"istable": 0}, or_filters=or_filters, pluck="name")

	bootinfo[BOOT_KEY] = sorted(set(candidates) - turned_off)
