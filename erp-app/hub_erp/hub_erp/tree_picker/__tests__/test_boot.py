# License: MIT

from types import SimpleNamespace
from unittest import mock

import frappe

from hub_erp.tree_picker import boot

# The DocType table: (name, is_tree, istable).
DOCTYPES = [
	("Warehouse", 1, 0),  # a tree by its own row
	("Issue Type", 0, 0),  # a tree only by a Property Setter
	("Project Type", 1, 0),  # a tree by its row, turned off by a Property Setter
	("Task Step", 1, 1),  # a child table: never listed
	("Child Tree", 0, 1),  # a child table a Property Setter turns on: never listed
	("Customer", 0, 0),  # not a tree
]

# The DocType-level `is_tree` Property Setters: (doc_type, value). Frappe stores the value as text.
SETTERS = [("Issue Type", "1"), ("Project Type", "0"), ("Child Tree", "1")]


def fake_get_all(doctype, filters=None, or_filters=None, fields=None, pluck=None):
	if doctype == "Property Setter":
		assert filters == {"doctype_or_field": "DocType", "property": "is_tree"}
		return [SimpleNamespace(doc_type=doc_type, value=value) for doc_type, value in SETTERS]

	assert doctype == "DocType"
	names = []
	for name, is_tree, istable in DOCTYPES:
		row = {"name": name, "is_tree": is_tree, "istable": istable}
		if any(row[field] != value for field, value in filters.items()):
			continue
		if not any(
			row[field] == value if op == "=" else row[field] in value for field, op, value in or_filters
		):
			continue
		names.append(name)
	return names


def test_the_boot_lists_the_trees_a_property_setter_makes_and_not_the_ones_it_turns_off():
	bootinfo = {}
	with mock.patch.object(frappe, "get_all", side_effect=fake_get_all):
		boot.extend_boot(bootinfo)

	assert bootinfo["hub_tree_doctypes"] == ["Issue Type", "Warehouse"]
