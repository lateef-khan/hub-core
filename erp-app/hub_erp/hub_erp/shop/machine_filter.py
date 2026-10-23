# License: MIT
"""The shop's machine filter: pick Brand > Machine Type > Machine on the left, and the list shows the parts that fit.

It is set in Shop Machine Filter Settings (`machine_settings.py`). When that page is not enabled, a company app can
turn it on with the `hub_erp_shop_machine_filter` hook: a dotted path to an object with
- `label`: the title of the box,
- `levels`: the Item fields the tree is made of, top to bottom (`("brand", "item_group")`). The machine is the last level,
- `filters`: Item filters a machine must also pass, or an empty dict. A value is what the field equals
  (`{"disabled": 0}`); a list is the values it may have, any of them (`{"brand": ["Spirit", "Sole"]}`).
Neither is there: the shop is Webshop's own.

A machine is an Item that has a default, active, submitted BOM. A part fits a machine when it is a line of that
BOM. Nothing is copied: the BOMs are read when a visitor picks a machine, and both ways are indexed (BOM `item`,
BOM Item `parent` and `item_code`).

The tree is never sent whole. A call gives one level (or one page of machines), and the page asks again when a
visitor opens a group. The parts are never sent whole either: `scope` turns the picked machines into a filter on
Webshop's own listing call, which pages as before (a LIMIT and an OFFSET).
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Count, IfNull
from frappe.utils import cint
from pypika import Field

from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shop import machine_settings

HOOK = "hub_erp_shop_machine_filter"
# The `field_filters` key that carries the picked machines (Item codes).
KEY = "machine"
PAGE = 50
# The most machines one call takes: the chips of a pick, and the machines `scope` turns into parts.
MAX_PICK = 100
# The most Item codes one SQL `IN` list takes.
CHUNK = 1000
# An Item code that no part has: a pick with no part on it must list nothing, not everything.
NO_PART = "\x00"


def machine_setup():
	"""The setup of the machine filter: Shop Machine Filter Settings when it is enabled, else the last installed app's
	machine filter object, or None when neither is there."""
	from_settings = machine_settings.settings_setup()
	if from_settings:
		return from_settings
	found = hook_functions(HOOK)
	return found[-1] if found else None


def _machines(setup):
	"""The machine Items (a default, active, submitted BOM) that pass the app's filters, as a query."""
	item, bom = frappe.qb.DocType("Item"), frappe.qb.DocType("BOM")
	query = frappe.qb.from_(item).join(bom).on(bom.item == item.name).where(_is_default_bom(bom))
	for field, value in (setup.filters or {}).items():
		query = query.where(_passes(item, field, value))
	return item, query


def _is_default_bom(bom):
	"""The condition that a BOM is the default, active, submitted BOM of its Item: the one a machine's parts are read from."""
	return (bom.docstatus == 1) & (bom.is_active == 1) & (bom.is_default == 1)


def _default_bom_lines():
	"""A query over the lines of every default, active, submitted BOM: (the BOM table, the line table, the query)."""
	bom, line = frappe.qb.DocType("BOM"), frappe.qb.DocType("BOM Item")
	return bom, line, frappe.qb.from_(bom).join(line).on(line.parent == bom.name).where(_is_default_bom(bom))


def parts_on_boms_of(parents: list[str]) -> set[str]:
	"""The Item codes on the default, active, submitted BOM of any of these Items. The codes go in as bound values, a
	chunk at a time."""
	bom, line, query = _default_bom_lines()
	parts = set()
	for start in range(0, len(parents), CHUNK):
		chunk = parents[start : start + CHUNK]
		parts.update(
			query.where(bom.item.isin(chunk)).select(line.item_code).distinct().run(pluck="item_code")
		)
	return parts


def parents_of_part(part: str) -> list[str]:
	"""The Items that have this Item on their default, active, submitted BOM."""
	bom, line, query = _default_bom_lines()
	return query.where(line.item_code == part).select(bom.item).distinct().run(pluck="item")


def _passes(item, field, value):
	"""The condition that an Item's field equals `value`, or, for a list of values, is any of them. An empty list
	lets no machine pass."""
	column = Field(field, table=item)
	if not isinstance(value, list | tuple | set | frozenset):
		return column == value
	return column.isin(list(value)) if value else item.name == NO_PART


def _level(item, field):
	return IfNull(Field(field, table=item), "")


def _json_list(value) -> list:
	"""A list sent as JSON text (or already a list). Anything else is an empty list."""
	value = frappe.parse_json(value or "[]")
	return value if isinstance(value, list) else []


def _like(term: str) -> str:
	"""`%term%` with the characters LIKE reads as wildcards taken literally."""
	escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	return f"%{escaped}%"


def _with_group(rows: list[dict], levels: list[str]) -> list[dict]:
	"""Each machine row with `group`, its tree path as text (`Sole > Treadmills`); an empty level reads `-`."""
	for row in rows:
		row["group"] = " > ".join(row.pop(f"level_{n}") or "-" for n in range(len(levels)))
	return rows


def _machine_columns(item, levels: list[str]) -> list:
	return [
		item.name.as_("value"),
		item.item_name.as_("label"),
		*[_level(item, field).as_(f"level_{n}") for n, field in enumerate(levels)],
	]


@frappe.whitelist(allow_guest=True)
def get_machine_nodes(path=None, query=None, start=0):
	"""One step of the tree. `path` is the values picked so far, one for each level above (`["Spirit", "Treadmills"]`).
	Above the last level it answers the groups with their machine count; at the last level, or with a `query` (a
	part of a model code or name, searched across the whole tree), a page of machines. `has_more` says whether a
	next page exists; ask again with `start`."""
	setup = machine_setup()
	if not setup:
		return {"enabled": False}
	levels = list(setup.levels)
	path = [str(value) for value in _json_list(path)][: len(levels)]
	item, rows = _machines(setup)
	for field, value in zip(levels, path, strict=False):
		rows = rows.where(_level(item, field) == value)
	answer = {"enabled": True, "label": _(setup.label), "levels": levels, "path": path}
	if not query and len(path) < len(levels):
		value = _level(item, levels[len(path)])
		groups = (
			rows.select(value.as_("value"), Count("*").as_("count"))
			.groupby(value)
			.orderby(value)
			.run(as_dict=True)
		)
		return {**answer, "kind": "groups", "nodes": groups, "has_more": False}
	if query:
		like = _like(str(query))
		rows = rows.where(item.name.like(like) | item.item_name.like(like))
	found = (
		rows.select(*_machine_columns(item, levels))
		.orderby(item.item_name, item.name)
		.limit(PAGE + 1)
		.offset(max(cint(start), 0))
		.run(as_dict=True)
	)
	return {
		**answer,
		"kind": "machines",
		"nodes": _with_group(found, levels)[:PAGE],
		"has_more": len(found) > PAGE,
	}


@frappe.whitelist(allow_guest=True)
def get_machine_names(codes):
	"""The name of each machine code, for the chips of the machines a visitor has picked."""
	setup = machine_setup()
	if not setup:
		return []
	codes = [str(code) for code in _json_list(codes)][:MAX_PICK]
	item, rows = _machines(setup)
	return (
		rows.where(item.name.isin(codes))
		.select(item.name.as_("value"), item.item_name.as_("label"))
		.run(as_dict=True)
	)


def machines_in_scope(setup, codes: list[str]) -> dict[str, str]:
	"""Which of these Item codes are machines the tree lists (a default BOM, and the app's filters), with their names:
	`{code: item_name}`. The shop's parts diagrams (exploded_view/shop.py) show a drawing only of such a machine."""
	codes = [str(code) for code in dict.fromkeys(codes) if code]
	item, rows = _machines(setup)
	found = {}
	for start in range(0, len(codes), CHUNK):
		chunk = codes[start : start + CHUNK]
		for row in (
			rows.where(item.name.isin(chunk))
			.select(item.name.as_("value"), item.item_name.as_("label"))
			.distinct()
			.run(as_dict=True)
		):
			found[row["value"]] = row["label"]
	return found


def parts_fitting(setup, machines: list[str]) -> list[str]:
	"""The Item codes on the default, active BOM of any of the machines that pass the app's filters. A code of an
	Item the filters leave out (a brand not in the list) has no parts here, so a pick written in the address
	cannot reach it."""
	item, rows = _machines(setup)
	bom, line = frappe.qb.DocType("BOM"), frappe.qb.DocType("BOM Item")
	return (
		rows.join(line)
		.on(line.parent == bom.name)
		.where(item.name.isin(machines))
		.select(line.item_code)
		.distinct()
		.run(pluck="item_code")
	)


@frappe.whitelist(allow_guest=True)
def get_machines_for_part(item_code, start=0):
	"""The machines a published part fits: `total`, and a page of them (with their tree path), for the part's page.
	A machine whose BOM holds the part on more than one line counts once."""
	setup = machine_setup()
	if not setup or not frappe.db.exists("Website Item", {"item_code": item_code, "published": 1}):
		return {"total": 0, "nodes": [], "has_more": False}
	levels = list(setup.levels)
	item, rows = _machines(setup)
	bom, line = frappe.qb.DocType("BOM"), frappe.qb.DocType("BOM Item")
	rows = rows.join(line).on(line.parent == bom.name).where(line.item_code == item_code)
	total = rows.select(Count(item.name).distinct()).run()[0][0]
	found = (
		rows.select(*_machine_columns(item, levels))
		.distinct()
		.orderby(*[_level(item, field) for field in levels], item.item_name, item.name)
		.limit(PAGE + 1)
		.offset(max(cint(start), 0))
		.run(as_dict=True)
	)
	return {"total": total, "nodes": _with_group(found, levels)[:PAGE], "has_more": len(found) > PAGE}


def scope(args: dict) -> dict:
	"""Webshop's listing arguments with the picked machines turned into `item_code` in the parts that fit them.
	Arguments with no machine pick come back as they are."""
	setup = machine_setup()
	if KEY not in (args.get("field_filters") or {}) or not setup:
		return args
	field_filters = dict(args["field_filters"])
	machines = field_filters.pop(KEY)
	if isinstance(machines, str):
		machines = [machines]
	if not machines or not isinstance(machines, list):
		return {**args, "field_filters": field_filters}
	codes = parts_fitting(setup, [str(machine) for machine in machines][:MAX_PICK])
	picked = set(field_filters.get("item_code") or [])
	if picked:
		codes = [code for code in codes if code in picked]
	return {**args, "field_filters": {**field_filters, "item_code": codes or [NO_PART]}}
