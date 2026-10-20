# License: MIT
"""The calls the Parts Explorer's page, and any other page that picks parts, makes.

Each one checks that the user may read BOMs and Items, and the chosen BOM. `filters` is the filter bar: a dict, or
its JSON text (see `filters.py`).
"""

import frappe
from frappe import _

from hub_erp.parts_explorer import boms, compare, rows, settings
from hub_erp.parts_explorer import filters as filter_bar
from hub_erp.parts_explorer.columns import report_columns
from hub_erp.parts_explorer.stock import resolve_warehouse
from hub_erp.parts_explorer.types.page import Page
from hub_erp.parts_explorer.types.row import Row


@frappe.whitelist()
def get_rows(filters: str | dict | None = None, on_demand: int | str | bool = 0) -> list[dict]:
	"""All the top rows for the filters at once (the Script Report's call; the grid uses `get_page`). With
	`on_demand`, a "Loading..." row stands under each node that can open."""
	extra = filter_bar.extra_filters()
	found = rows.build(filter_bar.parse_filters(filters, extra), extra, bool(int(on_demand or 0)))
	return _as_dicts(found)


@frappe.whitelist()
def get_page(
	filters: str | dict | None = None,
	start: int | str = 0,
	page_length: int | str | None = None,
	sort_by: str | None = None,
	sort_order: str = "asc",
) -> dict:
	"""One page of the top rows, for the grid that loads more as the user scrolls.

	With no BOM chosen it lists every Item the user may read (Item Group, Search and Show disabled narrow it). With
	a BOM it lists the BOM's lines. `page_length` is cut to the site's "Max rows per call" (`max_page_length` in the
	answer); no `page_length` asks for that many. `sort_by` is a column in `items.SORT_FIELDS`, else the call is
	refused; with a BOM and no `sort_by`, the lines come in the BOM's order.

	With a BOM and `compare_with` (the filters), it lists the lines that differ between the two BOMs, a page at a time
	in the compare's order, marked in each row's `change` and `previous`; `header` lists the fields of the BOM itself
	that differ, and `changes` how many lines of each kind there are in all pages.

	Returns `rows` (each with `has_children`: it can open to `get_children`), `total` (the
	top rows in all pages), `next_start` (the `start` of the next page, None on the last), `expanded` (the rows
	already hold the matching rows under each top row, see `types/page.py`), `header` (a compare's BOM fields that
	differ: `fieldname`, `label`, `older`, `newer`), `changes` (a compare's `added`, `removed`, `changed` and
	`unchanged` counts), `max_page_length`, and
	`stock_warehouse` (the warehouse the stock columns count, blank for every warehouse).
	"""
	extra = filter_bar.extra_filters()
	chosen = filter_bar.parse_filters(filters, extra)
	found = rows.page(chosen, extra, int(start or 0), page_length, sort_by, sort_order)
	return _page_dict(found, chosen.warehouse)


@frappe.whitelist()
def get_columns() -> list[dict]:
	"""The grid's columns: the report's, with the Change column of a compare, without its Actions column. The BOM Item fields that are "In List View" are
	among them, so a field a company adds shows with no code."""
	rows.check_access()
	return [column for column in report_columns(compare=True) if column["fieldname"] != "actions"]


@frappe.whitelist()
def get_children(
	node: str | dict, filters: str | dict | None = None, alternatives_only: int | str | bool = 0
) -> list[dict]:
	"""The rows under one node: a machine's default BOM lines, or the sub-BOM lines of a line, then the
	alternatives of the part. `node` is one row of `get_rows` (its `key`, `kind`, `item_code`, `indent`, `bom`, `stock_qty`).
	With `alternatives_only` (a row of a page with `expanded` says so), only the alternatives: the sub-BOM is open already."""
	extra = filter_bar.extra_filters()
	found = rows.children(
		frappe.parse_json(node),
		filter_bar.parse_filters(filters, extra),
		extra,
		alternatives_only=bool(int(alternatives_only or 0)),
	)
	return _as_dicts(found)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_boms(doctype, txt, searchfield, start, page_len, filters=None):
	"""The BOM picker's query: a BOM by its name, item code, item name, or the day it was made (`2026`,
	`2026-10`, `2026-10-15`), each item's BOMs newest first, with Version, Created and State."""
	rows.check_access()
	return boms.search_boms(txt, start, page_len, frappe.parse_json(filters) if filters else None)


@frappe.whitelist()
def previous_bom(bom: str) -> str:
	"""The same item's newest submitted BOM made before `bom` (by Created), or blank when `bom` is the first.
	The Compare with filter starts from it."""
	rows.check_access(bom)
	return compare.previous_version(bom)


def _page_dict(found: Page, warehouse: str = "") -> dict:
	stock_warehouse = resolve_warehouse(warehouse)
	return {
		"rows": _as_dicts(found.rows),
		"total": found.total,
		"next_start": found.next_start,
		"expanded": found.expanded,
		"header": _header_dicts(found.header),
		"changes": found.changes,
		"max_page_length": settings.max_rows_per_call(),
		"stock_warehouse": stock_warehouse.name if stock_warehouse else "",
	}


def _header_dicts(header: list) -> list[dict]:
	"""The fields of the BOM itself that differ in a compare, with the label the user reads."""
	if not header:
		return []
	meta = frappe.get_meta("BOM")
	return [
		{"fieldname": name, "label": _(meta.get_label(name)), "older": was, "newer": now}
		for name, was, now in header
	]


def _as_dicts(found: list[Row]) -> list[dict]:
	return [row.to_dict() for row in found]
