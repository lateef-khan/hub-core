# License: MIT
"""The Item side of a row: the Item fields, the default BOM of a machine, the alternatives, and the attachments.

One query for each of them, for all the parts on the grid at once. No query runs for each row.
"""

import os

import frappe
from frappe.query_builder.functions import Count  # pyright: ignore[reportAttributeAccessIssue]  Count comes from pypika by star import

from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.search import engine
from hub_erp.search.rules import rule_of
from hub_erp.shared.like import like_contains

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
WHERE pair.item_code IN %(item_codes)s
UNION
SELECT pair.alternative_item_code AS item_code, pair.item_code AS alternative
FROM `tabItem Alternative` pair
WHERE pair.two_way = 1 AND pair.alternative_item_code IN %(item_codes)s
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


def _item_filters(item_groups, texts: dict[str, str], item_filters: list[list]) -> dict:
	"""The `frappe.get_list` arguments for the Items in one of the groups (every group when `item_groups` is None)
	whose code and name have the text typed under the Item and Item Name headings (`texts`, by column), and that pass
	the page's Filter button (`item_filters`, Frappe's `[doctype, fieldname, operator, value]`). A filter on a table of
	Item joins the table, so the query is distinct: an Item with several matching rows in the table is listed once.

	A text is found anywhere in its column through the Item rule's index (ERPNext's Item Search Index, docs/search.md),
	and the Items it gives are read again with the text. A text shorter than the rule's fewest characters filters
	nothing yet. While the index is not built, a text lists no Item."""
	filters = []
	if item_groups is not None:
		filters.append([ITEM, "item_group", "in", sorted(item_groups)])
	for column, field in TEXT_COLUMNS.items():
		text = (texts.get(column) or "").strip()
		if len(text) < rule_of(ITEM).min_chars:
			continue

		# No Item has a blank name, so a text the index finds nothing for lists nothing.
		filters.append([ITEM, "name", "in", engine.index_names(ITEM, text, [field]) or [""]])
		filters.append([ITEM, field, "like", like_contains(text)])
	filters += item_filters
	return {"filters": filters, "distinct": True}


def read_matching(item_codes: list[str], item_filters: list[list]) -> set[str]:
	"""Which of the Items pass the page's Filter button. Every one when there is no filter."""
	if not item_codes or not item_filters:
		return set(item_codes)
	found = frappe.get_all(ITEM, filters=[*item_filters, [ITEM, "name", "in", item_codes]], pluck="name")
	return set(found)


def list_items(
	item_groups,
	texts: dict[str, str],
	item_filters: list[list],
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
		**_item_filters(item_groups, texts, item_filters),
		fields=ITEM_FIELDS,
		order_by=order_by,
		offset=start,
		limit=limit,
	)
	return [_info(row) for row in rows]


def count_items(item_groups, texts: dict[str, str], item_filters: list[list]) -> int:
	"""How many Items the user may read match: the total of the pages of `list_items`. Counted around the distinct
	list, as Desk's own list count does (`frappe.desk.reportview.get_count`)."""
	names = frappe.get_list(
		ITEM,
		**_item_filters(item_groups, texts, item_filters),
		fields=["name"],
		order_by=None,
		run=0,
	)

	return int(frappe.qb.from_(names).select(Count("*")).run()[0][0])


def read_alternatives(item_codes: list[str]) -> dict[str, list[str]]:
	"""The alternative parts of each part, from ERPNext's Item Alternative, each list sorted."""
	if not item_codes:
		return {}
	rows = frappe.db.sql(
		ALTERNATIVES_QUERY,
		{"item_codes": tuple(item_codes)},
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
	were attached. `image` says the file is a picture; `src` is what the grid draws for it: the small version the site
	made when the picture was attached (thumbnails.py), nothing while there is none (the grid draws an icon, not the
	full picture). A private picture's small version is the call `get_thumbnail`, which checks that the user may read
	the File."""
	if not items:
		return {}
	files = _item_files({code: item.image for code, item in items.items()})
	return {code: (len(found), found[:ATTACHMENT_PREVIEW]) for code, found in files.items() if found}


def read_item_files(item_code: str) -> list[dict]:
	"""All the files of one Item, as `read_attachments` lists the first few: for the viewer that opens on the grid."""
	image = frappe.db.get_value(ITEM, item_code, "image") or ""
	return _item_files({item_code: image}).get(item_code, [])


def _item_files(images: dict[str, str]) -> dict[str, list[dict]]:
	"""The files of each Item in `images` (item code -> its image), the image first."""
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": ITEM, "attached_to_name": ["in", list(images)], "is_folder": 0},
		fields=["attached_to_name", "file_url", "file_name", "thumbnail_url"],
		order_by="creation asc, name asc",
	)
	found: dict[str, list[dict]] = {}
	for file in files:
		found.setdefault(file["attached_to_name"], []).append(
			_attachment(file["file_url"], file["file_name"], file["thumbnail_url"])
		)
	# The Item's image is a link to a file that may be attached to another document, so it is not among the files above.
	unattached = {
		code: image
		for code, image in images.items()
		if image and image not in (f["url"] for f in found.get(code, ()))
	}
	thumbnails = _thumbnails_of(list(unattached.values()))
	for code, image in unattached.items():
		found.setdefault(code, []).insert(0, _attachment(image, thumbnail=thumbnails.get(image, "")))
	return found


def _thumbnails_of(urls: list[str]) -> dict[str, str]:
	"""The small version of each of the files with these URLs, for the ones that have one."""
	if not urls:
		return {}
	rows = frappe.get_all(
		"File",
		filters={"file_url": ["in", urls], "thumbnail_url": ["is", "set"]},
		fields=["file_url", "thumbnail_url"],
	)
	return {row["file_url"]: row["thumbnail_url"] for row in rows}


def _attachment(url: str, name: str = "", thumbnail: str = "") -> dict:
	name = name or os.path.basename(url)
	extension = os.path.splitext(name)[1].lower()
	image = extension in PICTURE_EXTENSIONS
	# A drawing (SVG) is small and has no small version: it is its own.
	src = (url if extension == ".svg" else thumbnail or "") if image else ""
	return {"url": url, "name": name, "image": image, "src": src}
