# License: MIT
"""The Item side of a row: the Item fields, the default BOM of a machine, the alternatives, and the attachments.

One query for each of them, for all the parts on the grid at once. No query runs for each row.
"""

import os

import frappe

from hub_erp.item_explorer.types.item_info import ItemInfo

ITEM = "Item"
ITEM_FIELDS = [
	"name",
	"item_name",
	"item_group",
	"stock_uom",
	"brand",
	"disabled",
	"image",
]

# The columns the server can sort the Items by, and the Item field each one is. These are fields of the Item itself.
# The stock columns and Attachments are worked out only for the rows of a page, so sorting by one of them would mean
# working them out for every Item first.
SORT_FIELDS = {
	"item_code": "name",
	"item_name": "item_name",
	"item_group": "item_group",
	"brand": "brand",
	"stock_uom": "stock_uom",
}

# The columns of the Item list that have a filter box under the heading, and the Item field each one is.
TEXT_COLUMNS = {"item_code": "name", "item_name": "item_name"}

# How many of an Item's files the grid shows as small pictures; the rest are a count ("+2").
ATTACHMENT_PREVIEW = 3
PICTURE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".avif"}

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
		image=row["image"] or "",
	)


def read_items(item_codes: list[str]) -> dict[str, ItemInfo]:
	if not item_codes:
		return {}
	rows = frappe.get_all(ITEM, filters={"name": ["in", item_codes]}, fields=ITEM_FIELDS)
	return {row["name"]: _info(row) for row in rows}


def _item_filters(item_groups, texts: dict[str, str], show_disabled: bool) -> dict:
	"""The `frappe.get_list` arguments for the Items in one of the groups (every group when `item_groups` is None)
	whose code and name have the text typed under the Item and Item Name headings (`texts`, by column). Disabled ones
	only when `show_disabled`."""
	filters = {} if show_disabled else {"disabled": 0}
	if item_groups is not None:
		filters["item_group"] = ["in", sorted(item_groups)]
	for column, field in TEXT_COLUMNS.items():
		if texts.get(column):
			filters[field] = ["like", f"%{texts[column]}%"]
	return {"filters": filters}


def list_items(
	item_groups,
	texts: dict[str, str],
	show_disabled: bool,
	sort_by: str,
	descending: bool,
	start: int,
	limit: int,
) -> list[ItemInfo]:
	"""One page of the Items the user may read that match, sorted by one of `SORT_FIELDS` (then by code, so the
	pages never overlap)."""
	direction = "desc" if descending else "asc"
	order_by = f"`tab{ITEM}`.`{SORT_FIELDS[sort_by]}` {direction}"
	if sort_by != "item_code":
		order_by += f", `tab{ITEM}`.`name` {direction}"
	rows = frappe.get_list(
		ITEM,
		**_item_filters(item_groups, texts, show_disabled),
		fields=ITEM_FIELDS,
		order_by=order_by,
		offset=start,
		limit=limit,
	)
	return [_info(row) for row in rows]


def count_items(item_groups, texts: dict[str, str], show_disabled: bool) -> int:
	"""How many Items the user may read match: the total of the pages of `list_items`."""
	found = frappe.get_list(
		ITEM,
		**_item_filters(item_groups, texts, show_disabled),
		fields=[{"COUNT": "name", "as": "total"}],
		order_by=None,
	)
	return int(found[0]["total"]) if found else 0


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


def read_attachments(items: dict[str, ItemInfo]) -> dict[str, tuple[int, list[dict]]]:
	"""The files attached to each Item, plus its image when no attached file is that image: how many there are, and the
	first `ATTACHMENT_PREVIEW` of them as `{url, name, image, src}`, the Item's image first and then the files as they
	were attached. `image` says the file is a picture; `src` is what to draw for it, the small version when the site
	made one."""
	if not items:
		return {}
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": ITEM, "attached_to_name": ["in", list(items)], "is_folder": 0},
		fields=["attached_to_name", "file_url", "file_name", "thumbnail_url"],
		order_by="creation asc, name asc",
	)
	found: dict[str, list[dict]] = {}
	for file in files:
		found.setdefault(file["attached_to_name"], []).append(
			_attachment(file["file_url"], file["file_name"], file["thumbnail_url"])
		)
	for item in items.values():
		if item.image and item.image not in (file["url"] for file in found.get(item.name, ())):
			found.setdefault(item.name, []).insert(0, _attachment(item.image))
	return {code: (len(files), files[:ATTACHMENT_PREVIEW]) for code, files in found.items()}


def _attachment(url: str, name: str = "", thumbnail: str = "") -> dict:
	name = name or os.path.basename(url)
	image = os.path.splitext(name)[1].lower() in PICTURE_EXTENSIONS
	return {"url": url, "name": name, "image": image, "src": (thumbnail or url) if image else ""}
