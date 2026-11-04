# License: MIT
"""The calls the Item Explorer's page, and any other page that picks parts, makes.

Each one checks that the user may read BOMs and Items, and the chosen BOM. `filters` is the filter bar and the text
under the column headings: a dict, or its JSON text (see `filters.py`).
"""

import os

import frappe
from frappe import _

from hub_erp.item_explorer import boms, compare, items, rows, settings, thumbnails
from hub_erp.item_explorer.columns import grid_columns
from hub_erp.item_explorer.filters import parse_filters
from hub_erp.item_explorer.stock import resolve_warehouse
from hub_erp.item_explorer.types.page import Page
from hub_erp.item_explorer.types.row import Row


@frappe.whitelist()
def get_page(
	filters: str | dict | None = None,
	start: int | str = 0,
	page_length: int | str | None = None,
	sort_by: str | None = None,
	sort_order: str = "asc",
) -> dict:
	"""One page of the top rows, for the grid that loads more as the user scrolls.

	With no BOM chosen it lists every Item the user may read (Item Group, the text under the Item and Item Name
	headings, and the Filter button's Item filters, `filters.item_filters`, narrow it). With a BOM it lists the BOM's lines, which the text under any column
	heading with a box and the Item filters narrow too (`filters.columns`, by column). `page_length` is cut to the site's "Max rows per call" (`max_page_length` in the
	answer); no `page_length` asks for that many. `sort_by` is a column in `items.SORT_FIELDS`, else the call is
	refused; with a BOM and no `sort_by`, the lines come in the BOM's order.

	With a BOM and `compare_with` (the filters), it lists the lines that differ between the two BOMs, a page at a time
	in the compare's order, marked in each row's `change` and `previous`; `header` lists the fields of the BOM itself
	that differ, and `changes` how many lines of each kind there are in all pages.

	Returns `rows` (each with `has_children`: it can open to `get_children`), `total` (the
	top rows in all pages), `next_start` (the `start` of the next page, None on the last), `expanded` (the rows
	already hold the matching rows under each top row, see `types/page.py`), `header` (a compare's BOM fields that
	differ: `fieldname`, `label`, `older`, `newer`), `changes` (a compare's `added`, `removed`, `changed` counts), `max_page_length`, and
	`stock_warehouse` (the warehouse the stock columns count, blank for every warehouse).
	"""
	chosen = parse_filters(filters)
	found = rows.page(chosen, int(start or 0), page_length, sort_by, sort_order)
	return _page_dict(found, chosen.warehouse)


@frappe.whitelist()
def get_columns() -> list[dict]:
	"""The grid's columns, with the Change column of a compare. The BOM Item fields that are "In List View" are
	among them, so a field a company adds shows with no code. So are the money columns of the Item Explorer Settings
	that this user may read, right after Qty. `filterable` marks a column with a filter box under its heading;
	`currency` is the currency of a money column (blank: the site's default)."""
	rows.check_access()
	return grid_columns(compare=True)


@frappe.whitelist()
def get_children(
	node: str | dict, filters: str | dict | None = None, alternatives_only: int | str | bool = 0
) -> list[dict]:
	"""The rows under one node: a machine's default BOM lines, or the sub-BOM lines of a line, then the
	alternatives of the part. `node` is one row of `get_page` (its `key`, `kind`, `item_code`, `indent`, `bom`, `stock_qty`).
	With `alternatives_only` (a row of a page with `expanded` says so), only the alternatives: the sub-BOM is open already."""
	found = rows.children(
		frappe.parse_json(node),
		parse_filters(filters),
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


@frappe.whitelist()
def get_files(item_code: str) -> list[dict]:
	"""All the files of one Item, for the viewer that opens when a picture on the grid is clicked (a row carries only
	its first few). Each is `{url, name, image, src}`: the Item's image first, then the files as they were attached.
	The user must be able to read the Item."""
	frappe.has_permission("Item", "read", doc=item_code, throw=True)
	return items.read_item_files(item_code)


@frappe.whitelist()
def get_thumbnail(file: str) -> None:
	"""The small version of a private picture (its `thumbnail_url`), for the grid's `<img>`. Not for Guest; the user
	must be able to read the File."""
	doc = frappe.get_doc("File", file)
	frappe.has_permission("File", "read", doc=doc, throw=True)
	path = thumbnails.private_thumbnail(doc)
	if not path:
		raise frappe.DoesNotExistError
	with open(path, "rb") as source:
		frappe.local.response.filecontent = source.read()
	frappe.local.response.filename = os.path.basename(path)
	frappe.local.response.type = "download"
	frappe.local.response.display_content_as = "inline"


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
