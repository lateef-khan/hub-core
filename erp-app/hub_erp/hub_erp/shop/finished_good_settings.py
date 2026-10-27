# License: MIT
"""The finished good filter's values as a page: Shop Finished Good Filter Settings (a Single).

`finished_good_filter.finished_good_setup` uses it when it is enabled. It gives the same shape the `hub_erp_shop_finished_good_filter`
hook gives (`label`, `levels`, `filters`), so the rest of the finished good filter does not know where the values came from.
A filter row with "Include child groups" ticked becomes an `InTree` value.
"""

from types import SimpleNamespace

import frappe

from hub_erp.shop.in_tree import InTree

SETTINGS = "Shop Finished Good Filter Settings"
ITEM = "Item"
NUMBER_TYPES = {"Check": int, "Int": int, "Float": float, "Currency": float, "Percent": float}


def value_lines(text: str | None) -> list[str]:
	"""The values typed in a row, one on each line, in order, empty lines and repeats left out."""
	return list(dict.fromkeys(line.strip() for line in (text or "").splitlines() if line.strip()))


def is_item_field(fieldname: str) -> bool:
	"""Whether Item has a column of this name: a field that holds a value, or one of Frappe's own (`name`, `creation`)."""
	if fieldname in frappe.model.default_fields:
		return True
	field = frappe.get_meta(ITEM).get_field(fieldname)
	return bool(field and field.fieldtype in frappe.model.data_fieldtypes)


def tree_doctype(fieldname: str) -> str | None:
	"""The tree DocType (one with a parent and nested set `lft` and `rgt`, like Item Group) that this Item field links
	to, or None when the field is not a link to a tree."""
	field = frappe.get_meta(ITEM).get_field(fieldname)
	if not field or field.fieldtype != "Link" or not field.options:
		return None
	return field.options if frappe.get_meta(field.options).is_tree else None


def typed(fieldname: str, value: str):
	"""The value as the field holds it: `0` for a Check field is the number 0, not the text.

	Raises ValueError when a number field gets a value that is not a number."""
	if fieldname in frappe.model.default_fields:
		return value
	field = frappe.get_meta(ITEM).get_field(fieldname)
	convert = NUMBER_TYPES.get(field.fieldtype) if field else None
	return convert(value) if convert else value


def settings_setup():
	"""The setup the page names, or None when the page is off or has no level."""
	settings = frappe.get_cached_doc(SETTINGS)
	levels = tuple(row.item_field for row in settings.levels if row.item_field)
	if not settings.enabled or not levels:
		return None
	filters = {}
	for row in settings.conditions:
		values = [typed(row.item_field, value) for value in value_lines(row.values)]
		if not values:
			continue
		if row.include_children:
			filters[row.item_field] = InTree(*values)
		else:
			filters[row.item_field] = values[0] if len(values) == 1 else values
	return SimpleNamespace(label=settings.title or "", levels=levels, filters=filters)
