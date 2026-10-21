# License: MIT
"""The row builder: the one function behind the Parts Explorer report and its API.

What the top rows are depends on the filters:

- **A BOM is chosen:** its lines, and under a line that has a sub-BOM, that BOM's lines, all levels (the way
  ERPNext's BOM Explorer walks them, with the quantity multiplied down). Item Group, Search and the filters of
  other apps keep a line that passes, and the rows above it.
- **No BOM, but an Item Group or Search:** the Items that match. An Item with a default BOM is a *machine*; it
  opens to that BOM.
- **Nothing chosen:** no rows from `build`, the report's call. `page` lists every Item.
- **A compare** (`compare_with` as well as a BOM): the lines of the two BOMs' own, not their sub-BOMs, each marked
  `added`, `removed`, `changed` or, for a line that is the same, nothing; see `compare.py`. They come added first,
  then removed, then changed, then the lines that did not change (only with `show_unchanged`), each in its BOM's
  order. Item Group, Search and the filters of other apps cut them like any other lines. `page` sends a compare
  a page at a time in that order, with how many lines of each kind there are in all pages.

`page` is the grid's call: one page of the top rows, sorted and counted on the server, with stock worked out for
the rows of that page only. Each row says if it `has_children`, so the browser shows an arrow with no placeholder.

`on_demand` leaves out what is under a node and sends one "Loading..." row in its place, for the browser to
swap with `children(node)` when the user opens the node. A node is a machine, a line with a sub-BOM, or a
part with alternatives. Without `on_demand` the alternatives are only counted. When a BOM is chosen with Item
Group, Search or a filter of another app, `on_demand` sends the same rows as without it, so a part deep in a
sub-BOM is found.
"""

from dataclasses import dataclass, replace

import frappe
from frappe import _
from frappe.utils import getdate

from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.parts_explorer import compare, settings
from hub_erp.parts_explorer.boms import BOM, read_bom_quantity, read_lines
from hub_erp.parts_explorer.columns import line_fields
from hub_erp.parts_explorer.filters import line_matches
from hub_erp.parts_explorer.items import (
	SORT_FIELDS,
	count_attachments,
	count_items,
	item_status,
	list_items,
	read_alternatives,
	read_default_boms,
	read_items,
)
from hub_erp.parts_explorer.stock import back_order, read_stock_levels, resolve_warehouse
from hub_erp.parts_explorer.types.comparison import Comparison
from hub_erp.parts_explorer.types.filters import Filters
from hub_erp.parts_explorer.types.item_info import ItemInfo
from hub_erp.parts_explorer.types.page import Page
from hub_erp.parts_explorer.types.row import (
	ADDED,
	ALTERNATIVE,
	CHANGED,
	ITEM,
	LINE,
	MACHINE,
	PLACEHOLDER,
	REMOVED,
	UNCHANGED,
	Row,
)
from hub_erp.parts_explorer.types.scope import Scope

# How many BOM levels are opened under each other. A BOM that contains itself stops sooner.
MAX_DEPTH = 10


def check_access(bom: str = "") -> None:
	"""Stops a user who may not read BOMs and Items, or the chosen BOM."""
	frappe.has_permission(BOM, "read", doc=bom or None, throw=True)
	frappe.has_permission("Item", "read", throw=True)


def make_scope(filters: Filters, extra: list, today=None) -> Scope:
	return Scope(
		filters=filters,
		extra=extra,
		groups=_group_names(filters.item_group) if filters.item_group else None,
		warehouse=resolve_warehouse(filters.warehouse),
		today=today or getdate(),
		line_fields=[field["fieldname"] for field in line_fields()],
	)


@dataclass(frozen=True)
class Compared:
	"""The rows of a compare (stock and counts not worked out yet), the fields of the BOM itself that differ, and how
	many lines of each kind pass the filters: `added`, `removed`, `changed` and `unchanged` (also without
	`show_unchanged`)."""

	rows: list[Row]
	header: list[tuple[str, object, object]]
	changes: dict[str, int]


def build(filters: Filters, extra: list, on_demand: bool = False, today=None) -> list[Row]:
	"""The top rows for the filters, all at once. With no BOM, the first Items the site's limit allows
	(`settings.max_rows_per_call`)."""
	check_access(filters.bom)
	scope = make_scope(filters, extra, today)
	if filters.bom:
		on_demand = on_demand and not (filters.item_group or filters.search or filters.extra)
		rows = _bom_rows(scope, filters.bom, 0, "", 1.0, (filters.bom,), explode=not on_demand)
	elif filters.extra or not (filters.item_group or filters.search):
		return []
	else:
		rows = _item_rows(scope)
	rows = _fill(scope, rows)
	return _with_placeholders(rows) if on_demand else rows


def page(
	filters: Filters,
	extra: list,
	start: int = 0,
	page_length: int | str | None = None,
	sort_by: str | None = None,
	sort_order: str = "asc",
	today=None,
) -> Page:
	"""One page of the top rows, for the grid that scrolls.

	- **No BOM:** every Item the user may read (the Item Group and Search narrow it; Show disabled applies), sorted
	  by `sort_by`, one page of them, and how many there are in all. A filter of another app needs a BOM, so with one
	  and no BOM the page is empty.
	- **A BOM chosen with Compare with:** one page of the lines that differ between the two BOMs, in the compare's
	  order (see `build_compare`), and how many of each kind there are in all pages (`Page.changes`).
	- **A BOM chosen:** the BOM's own lines, in the BOM's order or sorted by `sort_by`. With Item Group, Search or a
	  filter of another app the matching parts below the lines come too (see `Page.expanded`); a page counts top
	  lines. A row with matching rows below it has its sub-BOM open, so it opens only to its alternatives
	  (`alternatives_only`).

	`page_length` is cut to the site's limit. Stock, counts and the default BOM are worked out for the rows of the
	page only, so `sort_by` is one of `SORT_FIELDS`; anything else is refused.
	"""
	field, descending = check_sort(sort_by, sort_order)
	check_access(filters.bom)
	scope = make_scope(filters, extra, today)
	start, length = max(0, int(start or 0)), settings.page_length(page_length)
	if filters.bom and filters.compare_with:
		return _compare_page(scope, start, length)
	if filters.bom:
		return _bom_page(scope, start, length, field, descending)
	if filters.extra:
		return Page(rows=[], total=0, next_start=None)
	args = (scope.groups, filters.search, filters.show_disabled)
	items = list_items(*args, field or "item_code", descending, start, length)
	total = count_items(*args)
	return Page(
		rows=_fill(scope, _top_rows(scope, items)),
		total=total,
		next_start=_next_start(start, len(items), total),
	)


def build_compare(filters: Filters, extra: list, today=None) -> Compared:
	"""The lines of `filters.bom` and of `filters.compare_with`, marked with what changed from the second to the first."""
	check_access(filters.bom)
	return _compared(make_scope(filters, extra, today))


def _compared(scope: Scope) -> Compared:
	filters = scope.filters
	check_access(filters.compare_with)
	if filters.bom == filters.compare_with:
		frappe.throw(_("Choose a BOM other than {0} to compare it with.").format(filters.bom))
	older_lines, newer_lines = read_lines(filters.compare_with), read_lines(filters.bom)
	found = compare.compare(compare.read_diff(filters.compare_with, filters.bom), older_lines, newer_lines)
	_load_items(scope, [line["item_code"] for line in (*older_lines, *newer_lines)])
	marked: dict[str, list[Row]] = {ADDED: [], REMOVED: [], CHANGED: [], "": []}
	for bom, lines in ((filters.bom, newer_lines), (filters.compare_with, older_lines)):
		for line in lines:
			change = _change_of(bom == filters.bom, line["name"], found)
			if change is None:
				continue
			row, item, values = _line_row(scope, line, bom, 0, "", 1.0)
			if _passes(scope, item, line, values):
				marked[change].append(
					replace(row, change=change, previous=found.changed.get(line["name"], {}))
				)
	rows = [
		*marked[ADDED],
		*marked[REMOVED],
		*marked[CHANGED],
		*(marked[""] if filters.show_unchanged else []),
	]
	changes = {ADDED: len(marked[ADDED]), REMOVED: len(marked[REMOVED]), CHANGED: len(marked[CHANGED])}
	return Compared(rows=rows, header=found.header, changes={**changes, UNCHANGED: len(marked[""])})


def _compare_page(scope: Scope, start: int, length: int) -> Page:
	"""One page of a compare, with stock for its rows only. `expanded`: nothing opens under a row of a compare."""
	compared = _compared(scope)
	shown = compared.rows[start : start + length]
	return Page(
		rows=[replace(row, has_children=False) for row in _fill(scope, shown)],
		total=len(compared.rows),
		next_start=_next_start(start, len(shown), len(compared.rows)),
		expanded=True,
		header=compared.header,
		changes=compared.changes,
	)


def _change_of(in_chosen_bom: bool, name: str, found: Comparison) -> str | None:
	"""What the compare says about one BOM Item row: ADDED, CHANGED, blank for a line that is the same, or REMOVED.
	None for a row of the older BOM that was not removed: the chosen BOM has its line."""
	if in_chosen_bom:
		return ADDED if name in found.added else CHANGED if name in found.changed else ""
	return REMOVED if name in found.removed else None


def check_sort(sort_by: str | None, sort_order: str) -> tuple[str | None, bool]:
	"""The column to sort by (None: the natural order) and whether it is descending. Refuses a column the server
	can not sort by, and any order but asc and desc."""
	order = str(sort_order or "asc").lower()
	if order not in ("asc", "desc"):
		frappe.throw(_("Sort order must be asc or desc."))
	if sort_by and sort_by not in SORT_FIELDS:
		frappe.throw(_("The server can not sort by {0}.").format(sort_by))
	return sort_by or None, order == "desc"


def _next_start(start: int, shown: int, total: int) -> int | None:
	return start + shown if start + shown < total else None


def _bom_page(scope: Scope, start: int, length: int, field: str | None, descending: bool) -> Page:
	filters = scope.filters
	expanded = bool(filters.item_group or filters.search or filters.extra)
	found = _bom_rows(scope, filters.bom, 0, "", 1.0, (filters.bom,), explode=expanded)
	# Each top line with the rows under it.
	groups: list[list[Row]] = []
	for row in found:
		if row.indent == 0:
			groups.append([])
		groups[-1].append(row)
	if field:
		attribute = SORT_FIELDS[field]
		groups.sort(
			key=lambda group: str(getattr(scope.items[group[0].item_code], attribute) or "").casefold(),
			reverse=descending,
		)
	shown = groups[start : start + length]
	filled = _fill(scope, [row for group in shown for row in group])
	return Page(
		rows=_alternatives_only(filled) if expanded else filled,
		total=len(groups),
		next_start=_next_start(start, len(shown), len(groups)),
		expanded=expanded,
	)


def _alternatives_only(rows: list[Row]) -> list[Row]:
	"""The rows of a page that holds the matching rows below each top line. A row with rows below it in the page has
	its sub-BOM open already, so it opens only to its part's alternatives (`children(alternatives_only=True)`). A row
	with none below it opens as in any other page."""
	opened = {row.parent_key for row in rows}
	return [
		replace(row, has_children=row.kind != ALTERNATIVE and row.alternatives > 0, alternatives_only=True)
		if row.key in opened
		else row
		for row in rows
	]


def children(
	node: dict, filters: Filters, extra: list, today=None, alternatives_only: bool = False
) -> list[Row]:
	"""The rows under one node, as sent by `build(on_demand=True)`: `node` has the row's `key`, `kind`,
	`item_code`, `indent`, `bom` and `stock_qty`.

	A machine's default BOM lines, or the sub-BOM lines of a line, then the part's alternatives. They are not
	cut by Item Group, Search or the filters of other apps: those choose the top rows, and a node the user
	opens shows everything under it. Show disabled still applies. A node with something to open has a
	"Loading..." row under it. With `alternatives_only` the part's sub-BOM is open in the rows already (a row
	with matching rows below it, in a BOM chosen with Item Group, Search or a filter of another app, see
	`Page.expanded`), so only the alternatives come back.
	"""
	kind, key, item_code = node.get("kind"), node["key"], node["item_code"]
	indent = int(node.get("indent") or 0) + 1
	opened = replace(filters, bom="", item_group="", search="", extra={})
	bom = ""
	if kind == MACHINE:
		bom = read_default_boms([item_code]).get(item_code, "")
	elif kind == LINE and not alternatives_only:
		bom = node.get("bom") or ""
	check_access(bom)
	scope = make_scope(opened, extra, today)
	rows: list[Row] = []
	if bom:
		multiplier = float(node.get("stock_qty") or 1) / read_bom_quantity(bom) if kind == LINE else 1.0
		rows += _bom_rows(scope, bom, indent, key, multiplier, (bom,), explode=False)
	if kind != ALTERNATIVE:
		rows += [
			Row(key=f"alt:{key}/{code}", kind=ALTERNATIVE, indent=indent, item_code=code, parent_key=key)
			for code in read_alternatives([item_code], filters.show_disabled).get(item_code, [])
		]
	return _with_placeholders(_fill(scope, rows))


def _group_names(group: str) -> frozenset[str]:
	"""The group and every group under it (the Item Group tree's `lft` and `rgt`)."""
	place = frappe.db.get_value("Item Group", group, ["lft", "rgt"])
	if not place:
		return frozenset()
	names = frappe.get_all(
		"Item Group", filters={"lft": [">=", place[0]], "rgt": ["<=", place[1]]}, pluck="name"
	)
	return frozenset(names)


def _load_items(scope: Scope, item_codes: list[str]) -> None:
	scope.items.update(read_items([code for code in dict.fromkeys(item_codes) if code not in scope.items]))


def _passes(scope: Scope, item: ItemInfo, line: dict, values: dict) -> bool:
	"""Whether a BOM line is kept by the filters: Show disabled, Item Group, the filters of other apps, Search."""
	filters = scope.filters
	if item.disabled and not filters.show_disabled:
		return False
	if scope.groups is not None and item.item_group not in scope.groups:
		return False
	if not line_matches(filters, line, scope.extra):
		return False
	if filters.search:
		text = filters.search.lower()
		haystack = [
			item.name,
			item.item_name,
			*(str(value) for value in values.values() if value not in (None, "")),
		]
		return any(text in part.lower() for part in haystack)
	return True


def _line_row(
	scope: Scope, line: dict, bom: str, indent: int, parent_key: str, multiplier: float
) -> tuple[Row, ItemInfo, dict]:
	"""One BOM Item row as a grid row, with its Item and its list view values. The Items must be loaded."""
	item = scope.items[line["item_code"]]
	key = f"{parent_key}/bom:{bom}/line:{line['name']}" if parent_key else f"bom:{bom}/line:{line['name']}"
	values = {fieldname: line.get(fieldname) for fieldname in scope.line_fields}
	row = Row(
		key=key,
		kind=LINE,
		indent=indent,
		item_code=item.name,
		parent_key=parent_key,
		item_name=item.item_name or line.get("item_name") or "",
		qty=multiplier * float(line["qty"] or 0),
		stock_qty=multiplier * float(line["stock_qty"] or 0),
		uom=line.get("uom") or item.stock_uom,
		bom=line.get("bom_no") or "",
		bom_item=line["name"],
		line_bom=bom,
		allow_alternative_item=bool(line.get("allow_alternative_item")),
		line_values=values,
	)
	return row, item, values


def _bom_rows(
	scope: Scope, bom: str, indent: int, parent_key: str, multiplier: float, path: tuple, explode: bool
) -> list[Row]:
	"""The lines of one BOM as rows, each followed by its sub-BOM's rows when `explode`."""
	lines = read_lines(bom)
	_load_items(scope, [line["item_code"] for line in lines])
	rows: list[Row] = []
	for line in lines:
		row, item, values = _line_row(scope, line, bom, indent, parent_key, multiplier)
		below: list[Row] = []
		if (
			explode
			and row.bom
			and len(path) < MAX_DEPTH
			and row.bom not in path
			and frappe.has_permission(BOM, "read", doc=row.bom)
		):
			sub_multiplier = row.stock_qty / read_bom_quantity(row.bom)
			below = _bom_rows(scope, row.bom, indent + 1, row.key, sub_multiplier, (*path, row.bom), explode)
		if below or _passes(scope, item, line, values):
			rows += [row, *below]
	return rows


def _item_rows(scope: Scope) -> list[Row]:
	"""The first Items that match, by code, as many as the site's limit allows."""
	filters = scope.filters
	items = list_items(
		scope.groups,
		filters.search,
		filters.show_disabled,
		"item_code",
		False,
		0,
		settings.max_rows_per_call(),
	)
	return _top_rows(scope, items)


def _top_rows(scope: Scope, items: list[ItemInfo]) -> list[Row]:
	scope.items.update({item.name: item for item in items})
	return [
		Row(
			key=f"item:{item.name}",
			kind=ITEM,
			indent=0,
			item_code=item.name,
			item_name=item.item_name,
		)
		for item in items
	]


def _fill(scope: Scope, rows: list[Row]) -> list[Row]:
	"""Item fields, Status, stock, counts and the default BOM, for all the rows with one query of each kind."""
	codes = sorted({row.item_code for row in rows})
	_load_items(scope, codes)
	items = {code: scope.items[code] for code in codes}
	levels = read_stock_levels(codes, scope.warehouse)
	alternatives = read_alternatives(codes, scope.filters.show_disabled)
	attachments = count_attachments(items)
	machines = read_default_boms(sorted({row.item_code for row in rows if row.kind == ITEM}))
	filled = []
	for row in rows:
		item = items[row.item_code]
		stock = levels.get(item.name, StockLevels())
		is_machine = row.kind == ITEM and item.name in machines
		bom = machines[item.name] if is_machine else row.bom
		count = 0 if row.kind == ALTERNATIVE else len(alternatives.get(item.name, ()))
		filled.append(
			replace(
				row,
				kind=MACHINE if is_machine else row.kind,
				item_name=row.item_name or item.item_name,
				status=item_status(item, scope.today),
				item_group=item.item_group,
				uom=row.uom or item.stock_uom,
				stock_uom=item.stock_uom,
				brand=item.brand,
				stock=stock.actual,
				reserved=stock.reserved,
				back_order=back_order(stock),
				available=stock.available,
				on_order=stock.ordered,
				alternatives=count,
				attachments=attachments.get(item.name, 0),
				bom=bom,
				has_children=row.kind != ALTERNATIVE and bool(bom or count),
			)
		)
	return filled


def _with_placeholders(rows: list[Row]) -> list[Row]:
	"""One "Loading..." row under each row that has something to open."""
	with_placeholders = []
	for row in rows:
		with_placeholders.append(row)
		if row.has_children:
			with_placeholders.append(
				Row(
					key=f"placeholder:{row.key}",
					kind=PLACEHOLDER,
					indent=row.indent + 1,
					item_code="",
					parent_key=row.key,
					item_name=_("Loading..."),
				)
			)
	return with_placeholders
