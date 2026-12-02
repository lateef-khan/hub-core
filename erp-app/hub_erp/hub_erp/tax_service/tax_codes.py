# License: MIT
"""Which tax code the tax service gets for an item.

The code lives on a Tax Group (one "Tax Code" field, for the provider chosen in Tax Service Settings). An Item
names its Tax Group, or follows its Item Group's, or the nearest Item Group above that names one: the same
inheritance the ERP uses for an Item's tax template.
"""

from collections.abc import Callable
from typing import NamedTuple

import frappe


class GroupNode(NamedTuple):
	"""One Item Group: the group above it and the Tax Group it names, when it names one."""

	parent: str | None
	tax_group: str | None


def tax_code_for(
	item_tax_group: str | None,
	item_group: str | None,
	tree: dict[str, GroupNode],
	codes: dict[str, str],
) -> str | None:
	"""The code for an item, or None for the service's own default. A Tax Group whose code is still blank gives None
	too: the group is the answer, and the accountant has not typed its code yet."""
	group = item_tax_group or nearest_tax_group(item_group, tree)
	if not group:
		return None
	return codes.get(group) or None


def nearest_tax_group(item_group: str | None, tree: dict[str, GroupNode]) -> str | None:
	"""The Tax Group of `item_group`, else of the closest group above it that names one."""
	seen: set[str] = set()
	while item_group and item_group in tree and item_group not in seen:
		seen.add(item_group)
		node = tree[item_group]
		if node.tax_group:
			return node.tax_group
		item_group = node.parent
	return None


def item_group_tree() -> dict[str, GroupNode]:
	"""Every Item Group with the group above it and its Tax Group. A site has a few hundred at most."""
	rows = frappe.get_all("Item Group", fields=["name", "parent_item_group", "tax_group"])
	return {row.name: GroupNode(row.parent_item_group, row.tax_group) for row in rows}


def group_codes() -> dict[str, str]:
	"""The Tax Code of every Tax Group, by name."""
	return {row.name: row.tax_code for row in frappe.get_all("Tax Group", fields=["name", "tax_code"])}


def item_tax_groups(item_codes: list[str]) -> dict[str, tuple[str | None, str | None]]:
	"""Each item's own Tax Group and its Item Group, in one query."""
	if not item_codes:
		return {}
	rows = frappe.get_all(
		"Item", filters={"name": ["in", item_codes]}, fields=["name", "tax_group", "item_group"]
	)
	return {row.name: (row.tax_group, row.item_group) for row in rows}


def tax_code_lookup(item_codes: list[str]) -> Callable[[str], str | None]:
	"""A function that gives each of `item_codes` its tax code, from three queries in all."""
	items = item_tax_groups(item_codes)
	tree = item_group_tree()
	codes = group_codes()

	def tax_code_of(item_code: str) -> str | None:
		own, group = items.get(item_code, (None, None))
		return tax_code_for(own, group, tree, codes)

	return tax_code_of


def tax_code_of_group(tax_group: str) -> str | None:
	"""The code of one Tax Group (the shipping one), or None when it names none or has no code yet."""
	return (group_codes().get(tax_group) or None) if tax_group else None
