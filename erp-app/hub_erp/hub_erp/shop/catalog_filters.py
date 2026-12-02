# License: MIT
"""The filters of a catalog row (Shop Catalog Settings, `shop/catalog_rule.py`), and what they mean.

A row has two optional filters, both in the framework's own filter format, the one a list view and a Number Card save: a JSON
list of `[doctype, fieldname, operator, value]`. The page edits them with `frappe.ui.FilterGroup`. Nothing here is
about brands or finished goods: a filter may use any field of Item, a custom field too, or of a table of Item.

- The item filters pick the Items the row may list.
- The BOM filters pick the Items that have parts. The row may list only the lines of their default, active, submitted
  BOM, which `finished_good_filter` reads for the finished good filter as well.

The framework turns every value of a filter into a bound parameter, so a value is never part of the SQL text.
"""

import frappe
from frappe import _

from hub_erp.shop import finished_good_filter

ITEM = "Item"
# `name` of a row of Item or of a table of Item: a filter row is [doctype, fieldname, operator, value].
FILTER_PARTS = 4


def item_group_names(text: str | None) -> list[str]:
	"""The Item Group names typed in a row, one on each line, in order, empty lines left out."""
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


def parse(raw: str | list | None) -> list[list]:
	"""The filters saved in a row's field as a list of `[doctype, fieldname, operator, value]`; an empty list for none.
	It throws when the text is not a list of filters, or when a filter reads a field that Item (or a table of Item)
	does not have."""
	if not raw:
		return []
	try:
		saved = frappe.parse_json(raw)
	except ValueError:
		saved = None
	if not isinstance(saved, list):
		frappe.throw(_("The filters are not a list of filters. Use Set filters to make them."))
	allowed = _doctypes_of_item()
	filters = []
	for entry in saved:
		if not isinstance(entry, list | tuple) or len(entry) < FILTER_PARTS:
			frappe.throw(_("Each filter needs a doctype, a field, an operator and a value."))
		doctype, fieldname, operator, value = entry[:FILTER_PARTS]
		if doctype not in allowed:
			frappe.throw(
				_("{0} is not Item or a table of Item, so it cannot be filtered here.").format(doctype)
			)
		if not _has_field(doctype, fieldname):
			frappe.throw(_("{0} has no field {1}.").format(doctype, fieldname))
		filters.append([doctype, fieldname, operator, value])
	return filters


def check(raw: str | list | None) -> str:
	"""`parse`, and a trial run of the filters on Item, so a bad operator or value is refused when the settings are saved
	and not on the first Item that saves. The filters as the text to save: empty text for none."""
	filters = parse(raw)
	if not filters:
		return ""
	try:
		frappe.get_all(ITEM, filters=filters, limit=1)
	except Exception as error:  # noqa: BLE001 - whatever the framework says is the reason the filters do not work
		frappe.throw(_("These filters do not work on Item: {0}").format(error))
	return frappe.as_json(filters, indent=None)


def _doctypes_of_item() -> set[str]:
	return {ITEM, *(field.options for field in frappe.get_meta(ITEM).get_table_fields())}


def _has_field(doctype: str, fieldname: str) -> bool:
	return fieldname in frappe.model.default_fields or bool(frappe.get_meta(doctype).has_field(fieldname))  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start


def matching_items(filters: list[list]) -> set[str]:
	"""The Items that match the filters. The same Item twice (a table filter) counts once."""
	return set(frappe.get_all(ITEM, filters=filters, pluck="name"))


def parts_of_items_matching(filters: list[list]) -> set[str]:
	"""Every Item on the default, active, submitted BOM of an Item that matches the filters."""
	return finished_good_filter.parts_on_boms_of(sorted(matching_items(filters)))


def is_part_of_items_matching(filters: list[list], item_code: str) -> bool:
	"""`parts_of_items_matching` for one Item: starts from the BOMs the Item is on, so it reads little."""
	parents = finished_good_filter.parents_of_part(item_code)
	chunk = finished_good_filter.CHUNK
	for start in range(0, len(parents), chunk):
		rows = frappe.get_all(
			ITEM,
			filters=[*filters, [ITEM, "name", "in", parents[start : start + chunk]]],
			pluck="name",
			limit=1,
		)
		if rows:
			return True
	return False


def item_matches(filters: list[list], item_code: str) -> bool:
	"""Whether one Item matches the filters (true for no filters)."""
	if not filters:
		return True
	return bool(
		frappe.get_all(ITEM, filters=[*filters, [ITEM, "name", "=", item_code]], pluck="name", limit=1)
	)
