# License: MIT
"""The rows of the tree picker (public/js/tree_picker/, docs/tree-picker.md): the list under every Link field of a Desk
form whose list is a tree.

One call, three answers:
- a small tree (up to `LOAD_WHOLE_LIMIT` rows) comes whole, and the page searches it itself;
- a big tree comes one level at a time (`parent`), `PAGE_LENGTH` rows a page;
- a search (`txt`) of a big tree sends the first `SEARCH_LIMIT` rows the Link box's own search finds, and the groups above
  them.

A row is `{name, parent, title, has_children, pickable}` (and `match` in a search), in the tree's own order (`lft`). `title`
is the DocType's title field (an Employee's name), or None. The field's `set_query` filters choose the rows a person can
pick (`pickable`). A group the filters leave out still comes when a row under it is picked,
so the tree keeps its shape; a person opens it but cannot pick it. Reads go through `frappe.get_list`, so a person sees
only the rows their roles and user permissions let them see, as in Frappe's own list (`frappe.desk.search.search_widget`).
"""

import copy

import frappe
from frappe import _

# Above this many rows a tree loads one level at a time. Warehouse, the biggest tree on the company's site, has about
# 2,000 rows, which the server reads in 2 ms and the page searches in a few ms.
LOAD_WHOLE_LIMIT = 5000
PAGE_LENGTH = 40
SEARCH_LIMIT = 50


@frappe.whitelist()
def rows(
	doctype: str,
	filters: str | dict | list | None = None,
	reference_doctype: str | None = None,
	parent: str | None = None,
	start: int = 0,
	txt: str | None = None,
) -> dict:
	tree = _Tree(doctype, frappe.parse_json(filters) if filters else None, reference_doctype)

	if txt:
		return {"rows": tree.search(txt), "complete": False}

	if parent is None and frappe.db.count(doctype) <= LOAD_WHOLE_LIMIT:
		return {"rows": tree.whole(), "complete": True}

	page, next_start = tree.level(parent or "", int(start or 0))
	return {"rows": page, "complete": False, "next": next_start}


class _Tree:
	def __init__(self, doctype: str, filters, reference_doctype: str | None):
		meta = frappe.get_meta(doctype)
		if not meta.is_tree:
			frappe.throw(_("{0} is not a tree.").format(_(doctype)))

		self.doctype = doctype
		self.reference_doctype = reference_doctype
		self.parent_field = meta.get("nsm_parent_field") or f"parent_{frappe.scrub(doctype)}"
		self.title_field = meta.title_field if meta.title_field and meta.has_field(meta.title_field) else None
		# The search gets the filters as the form gave them.
		self.given_filters = copy.deepcopy(filters)

		# As Frappe's own list: a disabled row is not offered, unless the field's filters say `include_disabled`.
		include_disabled = isinstance(filters, dict) and filters.pop("include_disabled", 0) == 1
		self.filters = _conditions(filters)
		if meta.has_field("disabled") and not include_disabled:
			self.filters.append(["disabled", "!=", 1])

	def whole(self) -> list[dict]:
		return self._with_groups_above(self._get(self.filters, limit_page_length=0))

	def search(self, txt: str) -> list[dict]:
		"""What the Link box's own list would find (its search fields, title and rules too), placed in the tree."""
		found = _link_search()(
			doctype=self.doctype,
			txt=txt,
			filters=self.given_filters,
			page_length=SEARCH_LIMIT,
			reference_doctype=self.reference_doctype,
		)
		names = [row[0] for row in found]
		if not names:
			return []

		rows = self._with_groups_above(self._get([["name", "in", names]], limit_page_length=0))
		for row in rows:
			row["match"] = row["name"] in names
		return rows

	def level(self, parent: str, start: int) -> tuple[list[dict], int | None]:
		"""One page of the rows right under `parent` ("" for the top), and the `start` of the next page (None when there
		is none). A group stays even when the filters leave it out: a row under it may be one they keep. The next page
		starts after the rows read, not the rows sent, as the filters may drop some."""
		under = [self.parent_field, "=", parent] if parent else [self.parent_field, "is", "not set"]
		page = self._get([under], limit_start=start, limit_page_length=PAGE_LENGTH + 1)
		next_start = start + PAGE_LENGTH if len(page) > PAGE_LENGTH else None
		page = page[:PAGE_LENGTH]

		kept = self._passing({row["name"] for row in page})
		shown = [row for row in page if row["name"] in kept or _has_children(row)]
		return [_out(row, row["name"] in kept) for row in shown], next_start

	def _with_groups_above(self, found: list[dict]) -> list[dict]:
		"""`found` and every group above a row of it, in tree order. A group above is pickable when the filters keep it."""
		have = {row["name"]: row for row in found}
		above = []
		wanted = {row["parent"] for row in found if row["parent"] and row["parent"] not in have}

		while wanted:
			groups = self._get([["name", "in", sorted(wanted)]], limit_page_length=0)
			for group in groups:
				have[group["name"]] = group
				above.append(group)
			wanted = {group["parent"] for group in groups if group["parent"] and group["parent"] not in have}

		kept = {row["name"] for row in found} | self._passing({group["name"] for group in above})
		ordered = sorted(have.values(), key=lambda row: row["lft"])
		return [_out(row, row["name"] in kept) for row in ordered]

	def _passing(self, names: set[str]) -> set[str]:
		if not names:
			return set()

		found = self._get([*self.filters, ["name", "in", sorted(names)]], limit_page_length=0)
		return {row["name"] for row in found}

	def _get(self, filters: list, **page) -> list[dict]:
		title = [f"{self.title_field} as title"] if self.title_field else []
		return frappe.get_list(
			self.doctype,
			filters=filters,
			fields=["name", f"{self.parent_field} as parent", "lft", "rgt", *title],
			order_by="lft asc",
			reference_doctype=self.reference_doctype,
			**page,
		)


def _link_search():
	"""Frappe's search of a Link box, or what an app puts in its place (Hub Core's search router, docs/search.md)."""
	replaced = (frappe.get_hooks("override_whitelisted_methods") or {}).get(
		"frappe.desk.search.search_widget"
	)
	return frappe.get_attr(replaced[-1] if replaced else "frappe.desk.search.search_widget")


def _conditions(filters) -> list:
	"""The field's filters as a list of conditions, from either form `set_query` gives: `{field: value}` (or
	`{field: [operator, value]}`) and `[[doctype, field, operator, value], ...]`."""
	if not filters:
		return []

	if isinstance(filters, dict):
		return [
			[field, *value] if isinstance(value, list | tuple) else [field, "=", value]
			for field, value in filters.items()
		]

	return [list(condition) for condition in filters]


def _has_children(row: dict) -> bool:
	return row["rgt"] - row["lft"] > 1


def _out(row: dict, pickable: bool) -> dict:
	return {
		"name": row["name"],
		"parent": row["parent"],
		"title": row.get("title"),
		"has_children": _has_children(row),
		"pickable": pickable,
	}
