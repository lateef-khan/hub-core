# License: MIT
"""The filters of a request: the filter bar's controls, and the text typed under a column's heading.

A column filter is on Item, Item Name, or a text field of BOM Item that has a column (a field a company adds, such as
Dyaco No., shows with no code). `columns.filterable_fields` lists them; a name that is not in it is ignored.
"""

from typing import Any

import frappe

from hub_erp.item_explorer.columns import filterable_fields
from hub_erp.item_explorer.types.filters import Filters


def parse_filters(raw: Any, filterable: list[str] | None = None) -> Filters:
	"""The filters of a request: a dict or its JSON text. Unknown names are ignored."""
	values = frappe.parse_json(raw) if raw else {}
	values = values if isinstance(values, dict) else {}
	return Filters(
		bom=_text(values.get("bom")),
		item_group=_text(values.get("item_group")),
		warehouse=_text(values.get("warehouse")),
		show_disabled=bool(int(values.get("show_disabled") or 0)),
		compare_with=_text(values.get("compare_with")),
		show_unchanged=bool(int(values.get("show_unchanged") or 0)),
		columns=_column_texts(values.get("columns"), filterable),
	)


def _column_texts(raw: Any, filterable: list[str] | None) -> dict[str, str]:
	if not isinstance(raw, dict):
		return {}
	allowed = filterable_fields() if filterable is None else filterable
	texts = {name: _text(raw.get(name)) for name in allowed}
	return {name: text for name, text in texts.items() if text}


def _text(value: Any) -> str:
	return str(value).strip() if value else ""
