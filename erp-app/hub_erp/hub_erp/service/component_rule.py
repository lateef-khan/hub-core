# License: MIT
"""Which Warranty Component an Item is in: the rule, with no framework in it, so `components.py` and the tests use the
same one.

A component lists the Items it covers (a spare part, or a service Item such as the labor) in two tables, as the ERP's Pricing Rule does: **Items** and **Item Groups**,
each row with **Is Excluded**. A row is any object with `component`, `is_excluded` and `item_code` or `item_group`.

- A part listed in a component's Items is in that component, whatever its group is.
- Else it is in the component whose Item Groups list its group or a group above it, unless that component excludes the
  part, its group or a group above it.
- An Item in no component has none: the caller decides what covers it (`components.component_for`).

An Item is in at most one component, so a component's save is refused when it would put a part in two (`item_clash`,
`group_clash`).
"""

from collections.abc import Iterable, Mapping


def component_of(
	item_code: str, chain: Iterable[str], item_rows: Iterable, group_rows: Iterable
) -> str | None:
	"""The component the Item is in, or None. `chain` is the Item's group and every group above it; `item_rows` and
	`group_rows` are the rows that name the Item and those groups."""
	item_rows = [row for row in item_rows if row.item_code == item_code]
	listed = sorted(row.component for row in item_rows if not row.is_excluded)
	if listed:
		return listed[0]
	excluded = {row.component for row in item_rows if row.is_excluded}
	found = sorted(group_components(chain, group_rows) - excluded)
	return found[0] if found else None


def group_components(chain: Iterable[str], group_rows: Iterable) -> set[str]:
	"""The components a group is in: each lists the group or one above it (`chain`, the group first) and excludes
	none of them."""
	chain = set(chain)
	rows = [row for row in group_rows if row.item_group in chain]
	excluding = {row.component for row in rows if row.is_excluded}
	return {row.component for row in rows if not row.is_excluded} - excluding


def item_clash(component: str, item_rows: Iterable, other_rows: Iterable) -> tuple[str, str] | None:
	"""The first Item the component lists that another component lists too, with that component: `(item_code, other)`.
	Excluded rows list nothing."""
	others = {}
	for row in other_rows:
		if not row.is_excluded and row.component != component:
			others.setdefault(row.item_code, row.component)
	for row in item_rows:
		if not row.is_excluded and row.item_code in others:
			return row.item_code, others[row.item_code]
	return None


def group_clash(
	component: str, group_rows: Iterable, other_rows: Iterable, chains: Mapping[str, Iterable[str]]
) -> tuple[str, str] | None:
	"""The first Item Group the component lists that is in another component too, with that component:
	`(item_group, other)`. `chains` gives each group its group and the groups above it. A group the component lists
	is in another when that one lists it or a group above it and excludes none of them; then an Item of that group with
	no row of its own would be in both, today or once it is made."""
	group_rows = list(group_rows)
	others = [row for row in other_rows if row.component != component]
	# When a group is in both, so is the lower of the two groups that put it there, so those are the ones to try.
	for row in [*group_rows, *others]:
		if row.is_excluded:
			continue
		chain = list(chains.get(row.item_group) or (row.item_group,))
		in_others = sorted(group_components(chain, others))
		if in_others and component in group_components(chain, group_rows):
			return row.item_group, in_others[0]
	return None
