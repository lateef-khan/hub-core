# License: MIT
"""The calls the Parts Explorer's page, and any other page that picks parts, makes.

Each one checks that the user may read BOMs and Items, and the chosen BOM. `filters` is the filter bar: a dict, or
its JSON text (see `filters.py`).
"""

import frappe

from hub_erp.parts_explorer import boms, compare, rows
from hub_erp.parts_explorer import filters as filter_bar
from hub_erp.parts_explorer.types.row import Row


@frappe.whitelist()
def get_rows(filters: str | dict | None = None, on_demand: int | str | bool = 0) -> list[dict]:
	"""The top rows for the filters. With `on_demand`, a "Loading..." row stands under each node that can open."""
	extra = filter_bar.extra_filters()
	found = rows.build(filter_bar.parse_filters(filters, extra), extra, bool(int(on_demand or 0)))
	return _as_dicts(found)


@frappe.whitelist()
def get_children(node: str | dict, filters: str | dict | None = None) -> list[dict]:
	"""The rows under one node: a machine's default BOM lines, or the sub-BOM lines of a line, then the
	alternatives of the part. `node` is one row of `get_rows` (its `key`, `kind`, `item_code`, `indent`, `bom`, `stock_qty`)."""
	extra = filter_bar.extra_filters()
	found = rows.children(frappe.parse_json(node), filter_bar.parse_filters(filters, extra), extra)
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


def _as_dicts(found: list[Row]) -> list[dict]:
	return [row.to_dict() for row in found]
