# License: MIT
"""The attributes an Item is expected to have: the ones listed on its Item Group and on every group above it.
Item `validate` adds an empty row for each one the Item does not have yet. It never removes a row, so a row a
user typed, or one that stayed after the Item moved to another group, is kept."""

import frappe

SPEC_ATTRIBUTES = "spec_attributes"
ITEM_GROUP = "Item Group"
ITEM_GROUP_SPEC_ATTRIBUTE = "Item Group Spec Attribute"


def order_expected(groups: list[str], rows: list[dict]) -> list[str]:
	"""The attribute of each row once, the first group's rows first (`groups` is nearest first), then the next
	group's, each group's in its own row order."""
	rank = {group: position for position, group in enumerate(groups)}
	attributes = []
	for row in sorted(rows, key=lambda row: (rank[row["parent"]], row["idx"])):
		if row["attribute"] not in attributes:
			attributes.append(row["attribute"])
	return attributes


def expected_attributes(item_group: str | None) -> list[str]:
	"""The attributes listed on the group and on its parent groups, nearest group first."""
	if not item_group:
		return []
	left, right = frappe.db.get_value(ITEM_GROUP, item_group, ["lft", "rgt"])
	# The group itself and every group whose range holds it, nearest first (a nested set: the ERP's tree).
	groups = frappe.get_all(
		ITEM_GROUP, filters={"lft": ["<=", left], "rgt": [">=", right]}, pluck="name", order_by="lft desc"
	)
	rows = frappe.get_all(
		ITEM_GROUP_SPEC_ATTRIBUTE,
		filters={"parenttype": ITEM_GROUP, "parent": ["in", groups]},
		fields=["parent", "attribute", "idx"],
	)
	return order_expected(groups, rows)


def add_expected_rows(doc, method=None) -> None:
	"""The `validate` hook of Item: an empty row for each expected attribute the Item has no row for."""
	have = {row.get("attribute") for row in doc.get(SPEC_ATTRIBUTES) or []}
	for attribute in expected_attributes(doc.get("item_group")):
		if attribute not in have:
			doc.append(SPEC_ATTRIBUTES, {"attribute": attribute})
			have.add(attribute)
