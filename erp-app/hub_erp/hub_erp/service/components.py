# License: MIT
"""The spare parts of each Warranty Component: its **Items** and **Item Groups** tables, read for the rule in
`component_rule.py`.

- `component_of(item_code)`: the component an Item is in, or None.
- `component_for(item_code)`: the component that decides whether a claim line or the labor is covered: the Item's own, or
  else Support Settings' Component for unlisted parts (None when that is blank: not covered, the approver's override
  applies).
- `check_component(doc)`: the Warranty Component's `validate`. A row is listed once; and no Item may end up in two
  components, so the save names the other one.
"""

from types import SimpleNamespace

import frappe
from frappe import _
from frappe.utils.nestedset import get_ancestors_of

from hub_erp.service import component_rule as rule
from hub_erp.service import settings

WARRANTY_COMPONENT = "Warranty Component"
COMPONENT_ITEM = "Warranty Component Item"
COMPONENT_ITEM_GROUP = "Warranty Component Item Group"
ITEM_GROUP = "Item Group"
ITEMS = "items"
ITEM_GROUPS = "item_groups"


def component_of(item_code: str) -> str | None:
	"""The Warranty Component the Item is in (`component_rule.component_of`), or None."""
	group = frappe.get_cached_value("Item", item_code, "item_group")
	chain = [group, *get_ancestors_of(ITEM_GROUP, group)] if group else []
	item_rows = _rows(COMPONENT_ITEM, {"item_code": item_code}, "item_code")
	group_rows = _rows(COMPONENT_ITEM_GROUP, {"item_group": ("in", chain)}, "item_group") if chain else []
	return rule.component_of(item_code, chain, item_rows, group_rows)


def component_for(item_code: str) -> str | None:
	"""The Item's own component, else the one for unlisted parts (`settings.unlisted_parts_component`), else None."""
	return component_of(item_code) or settings.unlisted_parts_component()


def check_component(doc) -> None:
	"""Refuses an Item or group listed twice, and an Item that would be in two components."""
	items, groups = doc.get(ITEMS) or [], doc.get(ITEM_GROUPS) or []
	_check_listed_once(items, "item_code", _("Items"))
	_check_listed_once(groups, "item_group", _("Item Groups"))
	name = doc.name
	mine_items = [_row(name, row, "item_code") for row in items]
	mine_groups = [_row(name, row, "item_group") for row in groups]
	other_filter = {"parent": ("!=", name)}
	clash = rule.item_clash(name, mine_items, _rows(COMPONENT_ITEM, other_filter, "item_code"))
	if clash:
		frappe.throw(_("Item {0} is in the Warranty Component {1} already.").format(*clash))
	clash = rule.group_clash(
		name, mine_groups, _rows(COMPONENT_ITEM_GROUP, other_filter, "item_group"), _group_chains()
	)
	if clash:
		frappe.throw(
			_(
				"Item Group {0} is in the Warranty Component {1} already. List it in one of them, or tick Is "
				"Excluded on it in the other."
			).format(*clash)
		)


def _check_listed_once(rows: list, fieldname: str, table: str) -> None:
	seen = set()
	for row in rows:
		value = row.get(fieldname)
		if value in seen:
			frappe.throw(_("Row {0} of {1}: {2} is listed already.").format(row.idx, table, value))
		seen.add(value)


def _row(component: str, row, fieldname: str) -> SimpleNamespace:
	return SimpleNamespace(
		**{
			"component": component,
			fieldname: row.get(fieldname),
			"is_excluded": int(bool(row.get("is_excluded"))),
		}
	)


def _rows(doctype: str, filters: dict, fieldname: str) -> list:
	return [
		SimpleNamespace(
			**{"component": row.parent, fieldname: row.get(fieldname), "is_excluded": row.is_excluded}
		)
		for row in frappe.get_all(
			doctype,
			filters={"parenttype": WARRANTY_COMPONENT, **filters},
			fields=["parent", fieldname, "is_excluded"],
		)
	]


def _group_chains() -> dict[str, list[str]]:
	"""Each Item Group, its group first and then each group above it, in one query."""
	parents = dict(frappe.get_all(ITEM_GROUP, fields=["name", "parent_item_group"], as_list=True))
	chains = {}
	for group in parents:
		chain, seen = [], set()
		node = group
		while node and node not in seen:
			chain.append(node)
			seen.add(node)
			node = parents.get(node)
		chains[group] = chain
	return chains
