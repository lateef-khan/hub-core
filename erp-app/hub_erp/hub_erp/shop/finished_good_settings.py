# License: MIT
"""The finished good filter's values as a page: Shop Finished Good Filter Settings (a Single).

`finished_good_filter.finished_good_setup` reads it when it is enabled. `filters` is in the framework's own filter format, the
same as the filters of Shop Catalog Settings (`catalog_filters.py`): a JSON list of `[doctype, fieldname, operator, value]`.
"""

from types import SimpleNamespace

import frappe

SETTINGS = "Shop Finished Good Filter Settings"
ITEM = "Item"


def is_item_field(fieldname: str) -> bool:
	"""Whether Item has a column of this name: a field that holds a value, or one of the framework's own (`name`, `creation`)."""
	if fieldname in frappe.model.default_fields:  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start
		return True
	field = frappe.get_meta(ITEM).get_field(fieldname)
	return bool(field and field.fieldtype in frappe.model.data_fieldtypes)  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start


def settings_setup():
	"""The setup the page names (`label`, `levels`, `filters`), or None when the page is off or has no level."""
	settings = frappe.get_cached_doc(SETTINGS)
	levels = tuple(row.item_field for row in settings.levels if row.item_field)
	if not settings.enabled or not levels:
		return None
	return SimpleNamespace(
		label=settings.title or "",
		levels=levels,
		filters=frappe.parse_json(settings.filters or "[]"),
	)
