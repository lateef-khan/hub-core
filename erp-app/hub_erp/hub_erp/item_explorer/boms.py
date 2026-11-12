# License: MIT
"""BOMs: which version of its item each one is, the BOM picker's search, and the lines of one BOM.

ERPNext's BOM has no date field. It names a BOM `BOM-<item>-<NNN>` (the next number for that item; an amended copy
is `BOM-<item>-<NNN>-<n>`), and Frappe keeps its `creation` time. The picker shows the number as Version, the
`creation` day as Created, and the state. It sorts and searches by Created, because a site can rename a BOM
and `creation` is always right.
"""

import re

import frappe
from frappe import _
from frappe.desk.reportview import get_match_cond

from hub_erp.item_explorer.types.bom_version import BomVersion
from hub_erp.search import engine
from hub_erp.shared.like import like_contains, like_prefix

BOM = "BOM"
ITEM = "Item"
SUBMITTED = 1
CANCELLED = 2
SEPARATOR = " · "
# An amended BOM is `<name>-<n>`: `001-1` is the first amendment of 001.
VERSION_PATTERN = re.compile(r"^(\d+)(?:-(\d+))?$")

# `%(name)s` parameters only. The text finds a BOM by the start of its number, or by its Item, which the Item rule's index
# finds anywhere in the code or the name (docs/search.md). A day or a month (`2026-10`, `2026-10-15`) is the start of its
# Created time.
SEARCH_QUERY = """
SELECT `tabBOM`.name, `tabBOM`.item, `tabBOM`.item_name, `tabBOM`.creation, `tabBOM`.docstatus, `tabBOM`.is_default, `tabBOM`.is_active
FROM `tabBOM`
WHERE `tabBOM`.docstatus = %(docstatus)s
	{conditions}
	{match_conditions}
ORDER BY `tabBOM`.item, `tabBOM`.creation DESC, `tabBOM`.name DESC
LIMIT %(page_len)s OFFSET %(start)s
"""

TEXT_CONDITION = """AND (
		`tabBOM`.name LIKE %(name_start)s
		OR (`tabBOM`.item IN %(items)s AND (`tabBOM`.item LIKE %(item_text)s OR `tabBOM`.item_name LIKE %(item_text)s))
	)"""
NAME_CONDITION = "AND `tabBOM`.name LIKE %(name_start)s"
DAY_CONDITION = "AND CAST(`tabBOM`.creation AS CHAR) LIKE %(day{index})s"
# A word that is a month or a day of the Created time.
DAY_WORD = re.compile(r"^\d{4}-\d{1,2}(?:-\d{1,2})?$")

FILTER_FIELDS = ("item", "is_active", "is_default", "docstatus")


def version_of(name: str, item: str) -> str:
	"""`001` for `BOM-<item>-001`, `001 (amended 1)` for `BOM-<item>-001-1`, blank for any other name."""
	prefix = f"BOM-{item}-"
	if not name.startswith(prefix):
		return ""
	match = VERSION_PATTERN.match(name.removeprefix(prefix))
	if not match:
		return ""
	number, amendment = match.groups()
	return f"{number} ({_('amended')} {amendment})" if amendment else number


def state_of(docstatus: int, is_default: bool, is_active: bool) -> str:
	if docstatus == CANCELLED:
		return _("Cancelled")
	if docstatus != SUBMITTED:
		return _("Draft")
	if is_default:
		return _("Default")
	return _("Active") if is_active else _("Inactive")


def describe(row) -> BomVersion:
	"""A BOM row (name, item, item_name, creation, docstatus, is_default, is_active) as the picker shows it."""
	return BomVersion(
		name=row["name"],
		item=row["item"],
		item_name=row["item_name"] or "",
		version=version_of(row["name"], row["item"]),
		created=str(row["creation"])[:10],
		state=state_of(row["docstatus"], bool(row["is_default"]), bool(row["is_active"])),
	)


def label(bom: BomVersion) -> str:
	"""`F63 Sole F63`, a new line, then `BOM-F63-001 · v001 · 2026-10-15 · Default`: what the picker's list shows
	for a BOM. The first line is the title and the second the subtitle (public/js/item_explorer/bom_choice.js)."""
	item = f"{bom.item} {bom.item_name}".strip() if bom.item_name != bom.item else bom.item
	version = f"v{bom.version}" if bom.version else ""
	return item + "\n" + SEPARATOR.join(part for part in (bom.name, version, bom.created, bom.state) if part)


def search_boms(txt: str, start: int, page_len: int, filters) -> list[tuple[str, str]]:
	"""The BOM picker's choices: `(BOM name, label)`, each item's BOMs newest Created first.

	Only submitted BOMs, unless `filters` says another `docstatus`. `filters` may also limit `item`,
	`is_active` and `is_default`. The user's BOM permissions (User Permissions and the like) apply.

	The words that are a month or a day (`2026-10`) match the start of Created; the rest is one text, found at the
	start of the BOM's number, or in its Item through the Item rule's index. While the index cannot answer (the text is
	shorter than three characters, or the index is not built yet), the text finds a BOM by its number only.
	"""
	params = {"docstatus": SUBMITTED, "start": int(start), "page_len": int(page_len)}
	conditions = []
	if isinstance(filters, dict):
		for fieldname in FILTER_FIELDS:
			if fieldname in filters:
				if fieldname == "docstatus":
					params["docstatus"] = int(filters[fieldname])
				else:
					params[fieldname] = filters[fieldname]
					conditions.append(f"AND `tabBOM`.{fieldname} = %({fieldname})s")
	words = (txt or "").split()
	for index, day in enumerate(word for word in words if DAY_WORD.match(word)):
		params[f"day{index}"] = like_prefix(day)
		conditions.append(DAY_CONDITION.format(index=index))

	text = " ".join(word for word in words if not DAY_WORD.match(word))
	if text:
		params["name_start"] = like_prefix(text)
		items = engine.index_names(ITEM, text, ["name", "item_name"])
		if items:
			params.update(items=tuple(items), item_text=like_contains(text))
		conditions.append(TEXT_CONDITION if items else NAME_CONDITION)

	query = SEARCH_QUERY.format(conditions="\n\t".join(conditions), match_conditions=get_match_cond(BOM))
	rows = frappe.db.sql(query, params, as_dict=True)
	return [(bom.name, label(bom)) for bom in map(describe, rows)]


def read_lines(bom: str) -> list[dict]:
	"""The lines of one BOM, in its own order. Every BOM Item field, custom ones too."""
	return frappe.get_all(
		"BOM Item", filters={"parent": bom}, fields=["*"], order_by="idx asc", parent_doctype=BOM
	)


def read_bom_quantity(bom: str) -> float:
	"""How many of its item the BOM makes: its lines are for this many."""
	return float(frappe.db.get_value(BOM, bom, "quantity") or 1)
