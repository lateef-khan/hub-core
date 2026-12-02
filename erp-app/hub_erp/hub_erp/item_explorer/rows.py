# License: MIT
"""The row builder behind the Item Explorer page's calls.

What the top rows are depends on the filters:

- **A BOM is chosen:** its lines. A line that has a sub-BOM opens to that BOM's lines, with the quantity multiplied
  down. With an Item Group or text under a column heading, every level is searched (the way the ERP's BOM
  Explorer walks them): a line that passes is kept, and the rows above it.
- **No BOM:** every Item, or with an Item Group or text under the Item or Item Name heading the Items that match. An
  Item with a default BOM is a *machine*; it opens to that BOM.
- **A compare** (`compare_with` as well as a BOM): the lines of the two BOMs' own, not their sub-BOMs, each marked
  `added`, `removed` or `changed` (a line that is the same in both is not listed); see `compare.py`. They come
  added first, then removed, then changed, each in its BOM's order. Item Group and the text under the column headings cut them like any other lines. `page` sends a compare
  a page at a time in that order, with how many lines of each kind there are in all pages.

`page` is the grid's call: one page of the top rows, sorted and counted on the server, with stock worked out for
the rows of that page only, and the money columns of the settings worked out the same way. Each row says if it `has_children`, so the browser shows an arrow with no placeholder.

`children(node)` sends the rows under a node when the user opens it, with one "Loading..." row under each of them
that can open. A node is a machine, a line with a sub-BOM, or a part with alternatives.
"""

from dataclasses import dataclass, replace

import frappe
from frappe import _
from frappe.utils import getdate

from hub_erp.exploded_view.parts import boms_with_drawing
from hub_erp.item_explorer import compare, prices, settings
from hub_erp.item_explorer.boms import BOM, read_bom_quantity, read_lines
from hub_erp.item_explorer.columns import line_fields
from hub_erp.item_explorer.items import (
	SORT_FIELDS,
	TEXT_COLUMNS,
	count_items,
	list_items,
	read_alternatives,
	read_attachments,
	read_default_boms,
	read_items,
	read_matching,
)
from hub_erp.item_explorer.stock import back_order, read_stock_levels, resolve_warehouse
from hub_erp.item_explorer.types.comparison import Comparison
from hub_erp.item_explorer.types.filters import Filters
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.item_explorer.types.page import Page
from hub_erp.item_explorer.types.row import (
	ADDED,
	ALTERNATIVE,
	CHANGED,
	ITEM,
	LINE,
	MACHINE,
	PLACEHOLDER,
	REMOVED,
	Row,
)
from hub_erp.item_explorer.types.scope import Scope
from hub_erp.ordering.types.stock_levels import StockLevels

# How many BOM levels are opened under each other. A BOM that contains itself stops sooner.
MAX_DEPTH = 10


def check_access(bom: str = "") -> None:
	"""Stops a user who may not read BOMs and Items, or the chosen BOM."""
	frappe.has_permission(BOM, "read", doc=bom or None, throw=True)
	frappe.has_permission("Item", "read", throw=True)


def make_scope(filters: Filters, today=None) -> Scope:
	return Scope(
		filters=filters,
		groups=_group_names(filters.item_group) if filters.item_group else None,
		warehouse=resolve_warehouse(filters.warehouse),
		today=today or getdate(),
		price_columns=prices.readable_columns(),
		line_fields=[field["fieldname"] for field in line_fields()],
	)


@dataclass(frozen=True)
class Compared:
	"""The rows of a compare (stock and counts not worked out yet), the fields of the BOM itself that differ, and how
	many lines of each kind pass the filters: `added`, `removed` and `changed`."""

	rows: list[Row]
	header: list[tuple[str, object, object]]
	changes: dict[str, int]


def page(
	filters: Filters,
	start: int = 0,
	page_length: int | str | None = None,
	sort_by: str | None = None,
	sort_order: str = "asc",
	today=None,
) -> Page:
	"""One page of the top rows, for the grid that scrolls.

	- **No BOM:** every Item the user may read (the Item Group and the text under the Item and Item Name headings
	  narrow it; so do the Item filters of the Filter button), sorted by `sort_by`, one page of them, and how many there are in all. Text
	  under the heading of a BOM Item field needs a BOM, so with one and no BOM the page is empty.
	- **A BOM chosen with Compare with:** one page of the lines that differ between the two BOMs, in the compare's
	  order (see `build_compare`), and how many of each kind there are in all pages (`Page.changes`).
	- **A BOM chosen:** the BOM's own lines, in the BOM's order or sorted by `sort_by`. With an Item Group or text under
	  a column heading the matching parts below the lines come too (see `Page.expanded`); a page counts top
	  lines. A row with matching rows below it has its sub-BOM open, so it opens only to its alternatives
	  (`alternatives_only`).

	`page_length` is cut to the site's limit. Stock, counts and the default BOM are worked out for the rows of the
	page only, so `sort_by` is one of `SORT_FIELDS`; anything else is refused.
	"""
	field, descending = check_sort(sort_by, sort_order)
	check_access(filters.bom)
	scope = make_scope(filters, today)
	start, length = max(0, int(start or 0)), settings.page_length(page_length)
	if filters.bom and filters.compare_with:
		return _compare_page(scope, start, length)
	if filters.bom:
		return _bom_page(scope, start, length, field, descending)
	if set(filters.columns) - set(TEXT_COLUMNS):
		return Page(rows=[], total=0, next_start=None)
	args = (scope.groups, filters.columns, filters.item_filters)
	items = list_items(*args, field or "item_code", descending, start, length)
	total = count_items(*args)
	return Page(
		rows=_fill(scope, _top_rows(scope, items)),
		total=total,
		next_start=_next_start(start, len(items), total),
	)


def build_compare(filters: Filters, today=None) -> Compared:
	"""The lines of `filters.bom` and of `filters.compare_with`, marked with what changed from the second to the first."""
	check_access(filters.bom)
	return _compared(make_scope(filters, today))


def _compared(scope: Scope) -> Compared:
	filters = scope.filters
	check_access(filters.compare_with)
	if filters.bom == filters.compare_with:
		frappe.throw(_("Choose a BOM other than {0} to compare it with.").format(filters.bom))
	older_lines, newer_lines = read_lines(filters.compare_with), read_lines(filters.bom)
	found = compare.compare(compare.read_diff(filters.compare_with, filters.bom), older_lines, newer_lines)
	_load_items(scope, [line["item_code"] for line in (*older_lines, *newer_lines)])
	marked: dict[str, list[Row]] = {ADDED: [], REMOVED: [], CHANGED: []}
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
	rows = [*marked[ADDED], *marked[REMOVED], *marked[CHANGED]]
	changes = {ADDED: len(marked[ADDED]), REMOVED: len(marked[REMOVED]), CHANGED: len(marked[CHANGED])}
	return Compared(rows=rows, header=found.header, changes=changes)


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
	"""What the compare says about one BOM Item row: ADDED, CHANGED or REMOVED. None for a line that is the same in
	both BOMs, and for a row of the older BOM that was not removed (the chosen BOM has its line)."""
	if not in_chosen_bom:
		return REMOVED if name in found.removed else None

	if name in found.added:
		return ADDED

	return CHANGED if name in found.changed else None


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
	expanded = bool(filters.item_group or filters.columns)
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


def children(node: dict, filters: Filters, today=None, alternatives_only: bool = False) -> list[Row]:
	"""The rows under one node, as sent by `page` or `children`: `node` has the row's `key`, `kind`,
	`item_code`, `indent`, `bom` and `stock_qty`.

	A machine's default BOM lines, or the sub-BOM lines of a line, then the part's alternatives. They are not
	cut by Item Group or the text under a column heading: those choose the top rows, and a node the user
	opens shows everything under it. The Item filters of the Filter button still apply. A node with something to open has a
	"Loading..." row under it. With `alternatives_only` the part's sub-BOM is open in the rows already (a row
	with matching rows below it, in a BOM chosen with an Item Group or text under a column heading, see
	`Page.expanded`), so only the alternatives come back.
	"""
	kind, key, item_code = node.get("kind"), node["key"], node["item_code"]
	indent = int(node.get("indent") or 0) + 1
	opened = replace(filters, bom="", item_group="", columns={})
	bom = ""
	if kind == MACHINE:
		bom = read_default_boms([item_code]).get(item_code, "")
	elif kind == LINE and not alternatives_only:
		bom = node.get("bom") or ""
	check_access(bom)
	scope = make_scope(opened, today)
	rows: list[Row] = []
	if bom:
		multiplier = float(node.get("stock_qty") or 1) / read_bom_quantity(bom) if kind == LINE else 1.0
		rows += _bom_rows(scope, bom, indent, key, multiplier, (bom,), explode=False)
	if kind != ALTERNATIVE:
		rows += [
			Row(key=f"alt:{key}/{code}", kind=ALTERNATIVE, indent=indent, item_code=code, parent_key=key)
			for code in _passing(scope, _all_alternatives_of(scope, [item_code])).get(item_code, [])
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
	new = [code for code in dict.fromkeys(item_codes) if code not in scope.items]
	found = read_items(new)
	scope.items.update(found)
	scope.passing |= read_matching(list(found), scope.filters.item_filters)


def _all_alternatives_of(scope: Scope, codes: list[str]) -> dict[str, list[str]]:
	"""Every alternative of each part, whatever the page's Filter button says. Their Items are loaded."""
	found = read_alternatives(codes)
	_load_items(scope, [code for alternatives in found.values() for code in alternatives])
	return found


def _passing(scope: Scope, alternatives: dict[str, list[str]]) -> dict[str, list[str]]:
	"""The alternatives that pass the page's Filter button."""
	kept = {code: [a for a in found if a in scope.passing] for code, found in alternatives.items()}
	return {code: found for code, found in kept.items() if found}


def _passes(scope: Scope, item: ItemInfo, line: dict, values: dict) -> bool:
	"""Whether a BOM line is kept by the filters: the Filter button, Item Group, and the text under each column
	heading, which the column's value has in it, whatever the case."""
	filters = scope.filters
	if item.name not in scope.passing:
		return False
	if scope.groups is not None and item.item_group not in scope.groups:
		return False
	shown = {"item_code": item.name, "item_name": item.item_name or line.get("item_name") or "", **values}
	return all(
		text.casefold() in str(shown.get(column) or "").casefold() for column, text in filters.columns.items()
	)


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


def _top_rows(scope: Scope, items: list[ItemInfo]) -> list[Row]:
	scope.items.update({item.name: item for item in items})
	# The list query has applied the filters already.
	scope.passing |= {item.name for item in items}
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
	"""Item fields, stock, attachments, the money columns and the default BOM, for all the rows with one query of each
	kind."""
	codes = sorted({row.item_code for row in rows})
	_load_items(scope, codes)
	items = {code: scope.items[code] for code in codes}
	every_alternative = _all_alternatives_of(scope, codes)
	alternatives = _passing(scope, every_alternative)
	# Any enabled part with stock is offered in place of a short one, whatever the Filter button lists: a filter on
	# Brand or Item Group must not push an order to backorder. A disabled part is never offered.
	offered = {
		code: [a for a in found if not scope.items[a].disabled] for code, found in every_alternative.items()
	}
	offered_codes = sorted({code for found in offered.values() for code in found} - set(codes))
	levels = read_stock_levels(sorted({*codes, *offered_codes}), scope.warehouse)
	attachments = read_attachments(items)
	money = prices.read_prices(scope.price_columns, items, scope.today, scope.warehouse)
	machines = read_default_boms(sorted({row.item_code for row in rows if row.kind == ITEM}))
	drawn = boms_with_drawing([*machines.values(), *(row.bom for row in rows)])
	filled = []
	for row in rows:
		item = items[row.item_code]
		stock = levels.get(item.name, StockLevels())
		is_machine = row.kind == ITEM and item.name in machines
		bom = machines[item.name] if is_machine else row.bom
		count = 0 if row.kind == ALTERNATIVE else len(alternatives.get(item.name, ()))
		attached, previews = attachments.get(item.name, (0, []))
		filled.append(
			replace(
				row,
				kind=MACHINE if is_machine else row.kind,
				item_name=row.item_name or item.item_name,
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
				alternatives_in_stock=[]
				if row.kind == ALTERNATIVE
				else _in_stock(scope, offered.get(item.name, []), levels),
				attachment_count=attached,
				attachments=previews,
				prices={name: found[item.name] for name, found in money.items() if item.name in found},
				bom=bom,
				drawing=bom in drawn,
				has_children=row.kind != ALTERNATIVE and bool(bom or count),
			)
		)
	return filled


def _in_stock(scope: Scope, codes: list[str], levels: dict[str, StockLevels]) -> list[dict]:
	"""The alternatives in `codes` with Available above 0, the most available first."""
	found = [
		{
			"item_code": code,
			"item_name": scope.items[code].item_name,
			"stock_uom": scope.items[code].stock_uom,
			"available": levels.get(code, StockLevels()).available,
		}
		for code in codes
		if code in scope.items
	]
	return sorted(
		(one for one in found if one["available"] > 0), key=lambda one: (-one["available"], one["item_code"])
	)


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
