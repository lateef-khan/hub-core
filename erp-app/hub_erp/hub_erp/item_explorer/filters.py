# License: MIT
"""The filter bar, and the filters other apps add to it.

An app adds a filter with the `hub_erp_item_explorer_filters` hook: a list of dotted paths, each to an object with a
`fieldname`, a `label`, a `fieldtype` (and `options` for a Link or a Select), and a method
`matches(line, value) -> bool`. `line` is the BOM Item row as a dict, every field, custom ones too. A BOM line
shows only when `matches` is true for the value the user typed; a blank value leaves the filter off. The filter
works on BOM lines, so it needs a BOM chosen. The page and the picker dialog show the filter from the list that
`extend_boot` puts in `frappe.boot.hub_erp_item_explorer_filters`.
"""

from typing import Any

import frappe

from hub_erp.item_explorer.types.filters import Filters
from hub_erp.shared.company_hooks import hook_functions

HOOK = "hub_erp_item_explorer_filters"
BOOT_KEY = "hub_erp_item_explorer_filters"
BASE_FIELDS = ("bom", "item_group", "warehouse", "search", "show_disabled", "compare_with", "show_unchanged")


def extra_filters() -> list:
	"""The filter objects of every installed app, in install order."""
	return hook_functions(HOOK)


def boot_fields(filters: list) -> list[dict]:
	"""The filter bar fields the browser adds for the filters of other apps."""
	return [
		{
			"fieldname": entry.fieldname,
			"label": entry.label,
			"fieldtype": entry.fieldtype,
			"options": getattr(entry, "options", None) or "",
		}
		for entry in filters
	]


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook."""
	bootinfo[BOOT_KEY] = boot_fields(extra_filters())


def parse_filters(raw: Any, extra: list | None = None) -> Filters:
	"""The filters of a request: a dict or its JSON text. Unknown names are ignored."""
	values = frappe.parse_json(raw) if raw else {}
	values = values if isinstance(values, dict) else {}
	extra = extra_filters() if extra is None else extra
	return Filters(
		bom=_text(values.get("bom")),
		item_group=_text(values.get("item_group")),
		warehouse=_text(values.get("warehouse")),
		search=_text(values.get("search")),
		show_disabled=bool(int(values.get("show_disabled") or 0)),
		compare_with=_text(values.get("compare_with")),
		show_unchanged=bool(int(values.get("show_unchanged") or 0)),
		extra={
			entry.fieldname: values[entry.fieldname]
			for entry in extra
			if values.get(entry.fieldname) not in (None, "", 0, "0")
		},
	)


def line_matches(filters: Filters, line: dict, extra: list | None = None) -> bool:
	"""True when the BOM line passes every filter another app added."""
	extra = extra_filters() if extra is None else extra
	return all(
		entry.matches(line, filters.extra[entry.fieldname])
		for entry in extra
		if entry.fieldname in filters.extra
	)


def _text(value: Any) -> str:
	return str(value).strip() if value else ""
