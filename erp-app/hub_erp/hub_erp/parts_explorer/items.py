# License: MIT
"""The Item side of a row: the Item fields, the Status rule, the default BOM of a machine, the alternatives, and the
attachment counts.

One query for each of them, for all the parts on the grid at once. No query runs for each row.
"""

from datetime import date

import frappe
from frappe import _

from hub_erp.parts_explorer.types.item_info import ItemInfo

ITEM = "Item"
ITEM_FIELDS = [
	"name",
	"item_name",
	"item_group",
	"stock_uom",
	"brand",
	"disabled",
	"end_of_life",
	"has_variants",
	"variant_of",
	"image",
]

# Both directions of a two-way pair count. Each part appears once for each of its alternatives.
ALTERNATIVES_QUERY = """
SELECT pair.item_code AS item_code, pair.alternative_item_code AS alternative
FROM `tabItem Alternative` pair
INNER JOIN `tabItem` alternative_item ON alternative_item.name = pair.alternative_item_code
WHERE pair.item_code IN %(item_codes)s AND (%(show_disabled)s = 1 OR alternative_item.disabled = 0)
UNION
SELECT pair.alternative_item_code AS item_code, pair.item_code AS alternative
FROM `tabItem Alternative` pair
INNER JOIN `tabItem` alternative_item ON alternative_item.name = pair.item_code
WHERE pair.two_way = 1 AND pair.alternative_item_code IN %(item_codes)s
	AND (%(show_disabled)s = 1 OR alternative_item.disabled = 0)
"""

DEFAULT_BOM_QUERY = """
SELECT bom.item AS item_code, MIN(bom.name) AS bom
FROM `tabBOM` bom
WHERE bom.item IN %(item_codes)s AND bom.is_default = 1 AND bom.is_active = 1 AND bom.docstatus = 1
GROUP BY bom.item
"""


def _info(row) -> ItemInfo:
	return ItemInfo(
		name=row["name"],
		item_name=row["item_name"] or "",
		item_group=row["item_group"] or "",
		stock_uom=row["stock_uom"] or "",
		brand=row["brand"] or "",
		disabled=bool(row["disabled"]),
		end_of_life=row["end_of_life"],
		has_variants=bool(row["has_variants"]),
		variant_of=row["variant_of"] or "",
		image=row["image"] or "",
	)


def read_items(item_codes: list[str]) -> dict[str, ItemInfo]:
	if not item_codes:
		return {}
	rows = frappe.get_all(ITEM, filters={"name": ["in", item_codes]}, fields=ITEM_FIELDS)
	return {row["name"]: _info(row) for row in rows}


def find_items(item_groups, search: str, show_disabled: bool, limit: int) -> list[ItemInfo]:
	"""The Items in one of the groups (every group when `item_groups` is None) whose code or name has the
	search text, by code. Disabled ones only when `show_disabled`."""
	filters = {} if show_disabled else {"disabled": 0}
	if item_groups is not None:
		filters["item_group"] = ["in", sorted(item_groups)]
	or_filters = [["name", "like", f"%{search}%"], ["item_name", "like", f"%{search}%"]] if search else None
	rows = frappe.get_all(
		ITEM,
		filters=filters,
		or_filters=or_filters,
		fields=ITEM_FIELDS,
		order_by="name asc",
		limit=limit,
	)
	return [_info(row) for row in rows]


def item_status(item: ItemInfo, today: date) -> str:
	"""ERPNext's own rule for the Item list's indicator (`item_list.js`), so the grid and the list agree."""
	if item.disabled:
		return _("Disabled")
	if item.end_of_life and item.end_of_life < today:
		return _("Expired")
	if item.has_variants:
		return _("Template")
	if item.variant_of:
		return _("Variant")
	return _("Enabled")


def read_alternatives(item_codes: list[str], show_disabled: bool) -> dict[str, list[str]]:
	"""The alternative parts of each part, from ERPNext's Item Alternative, each list sorted."""
	if not item_codes:
		return {}
	rows = frappe.db.sql(
		ALTERNATIVES_QUERY,
		{"item_codes": tuple(item_codes), "show_disabled": int(show_disabled)},
		as_dict=True,
	)
	found: dict[str, set[str]] = {}
	for row in rows:
		found.setdefault(row["item_code"], set()).add(row["alternative"])
	return {item_code: sorted(alternatives) for item_code, alternatives in found.items()}


def read_default_boms(item_codes: list[str]) -> dict[str, str]:
	"""The default, active, submitted BOM of each part that has one: what makes a part a machine."""
	if not item_codes:
		return {}
	rows = frappe.db.sql(DEFAULT_BOM_QUERY, {"item_codes": tuple(item_codes)}, as_dict=True)
	return {row["item_code"]: row["bom"] for row in rows}


def count_attachments(items: dict[str, ItemInfo]) -> dict[str, int]:
	"""The files attached to each Item, plus its image when no attached file is that image."""
	if not items:
		return {}
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": ITEM, "attached_to_name": ["in", list(items)], "is_folder": 0},
		fields=["attached_to_name", "file_url"],
	)
	urls: dict[str, set[str]] = {}
	counts: dict[str, int] = {}
	for file in files:
		urls.setdefault(file["attached_to_name"], set()).add(file["file_url"])
		counts[file["attached_to_name"]] = counts.get(file["attached_to_name"], 0) + 1
	for item in items.values():
		if item.image and item.image not in urls.get(item.name, ()):
			counts[item.name] = counts.get(item.name, 0) + 1
	return counts
