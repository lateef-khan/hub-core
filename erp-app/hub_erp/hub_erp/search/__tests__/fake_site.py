# License: MIT
"""An in-memory site for the search tests: tables of rows, what the caller may read, Global Search's index, and the answers
MariaDB gives to the reads the engine makes."""

import re
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock


class Row(dict):
	"""A row as Frappe gives it (`frappe._dict`): read by key or by attribute."""

	__getattr__ = dict.get


def like(value, pattern: str) -> bool:
	"""MariaDB's `value LIKE pattern` with its default escape, in a case-insensitive collation: `%` is any text, `_` any one
	character, and a backslash makes the character after it plain."""
	parts, chars = [], iter(pattern)
	for char in chars:
		if char == "\\":
			parts.append(re.escape(next(chars, "\\")))
		elif char == "%":
			parts.append(".*")
		elif char == "_":
			parts.append(".")
		else:
			parts.append(re.escape(char))

	return re.fullmatch("".join(parts), str(value or ""), re.IGNORECASE | re.DOTALL) is not None


def matches(row: Row, field: str, operator: str, value) -> bool:
	have = row.get(field)
	if operator == "=":
		return str(have or "").casefold() == str(value).casefold()
	if operator == "!=":
		return have != value
	if operator == "like":
		return like(have, value)
	if operator == "in":
		return have in value
	if operator == "is":
		return bool(have) == (value == "set")
	raise AssertionError(f"the fake site does not read {operator}")


class Meta:
	"""A DocType's meta: its fields with their types, its title field and its search fields."""

	def __init__(self, fields: dict[str, str], title_field=None, search_fields=None):
		self.fields = fields
		self.title_field = title_field
		self.search_fields = search_fields

	def has_field(self, name):
		return name in self.fields

	def get_field(self, name):
		return SimpleNamespace(fieldtype=self.fields[name]) if name in self.fields else None


class FakeSite:
	def __init__(self):
		self.tables: dict[str, list[Row]] = {}
		self.metas: dict[str, Meta] = {}
		# The documents the caller's own read leaves out, as (DocType, name), and the DocTypes the caller may not search.
		self.hidden: set[tuple[str, str]] = set()
		self.denied: set[str] = set()
		# Global Search's rows: {doctype, name, content}, the content as Frappe writes it ("Label : value ||| ...").
		self.index: list[dict] = []
		self.reads: list[tuple[str, str, dict]] = []
		# The outside indexes of the rules (`SearchRule.index`), by their dotted path.
		self.outside: dict[str, object] = {}

	def add(self, doctype: str, name: str, **values) -> None:
		self.tables.setdefault(doctype, []).append(Row(name=name, **values))

	def indexed(self, doctype: str, name: str, *values: str) -> None:
		self.index.append({"doctype": doctype, "name": name, "content": " ||| ".join(values)})

	def item_search_index(self, path: str, *, built: bool = True) -> None:
		"""ERPNext's Item Search Index (erpnext/stock/doctype/item/item_search.py, `get_item_search_candidates`) at `path`. A
		trigram index finds each piece of the text between `%` and `_` of three letters or more anywhere in an Item's
		fields, ignoring case, so it gives a superset of the Items that hold the text as typed. Like ERPNext's, it leaves out
		templates and disabled Items. It answers None when it is off or not built, when no piece is long enough, or when the
		text holds a backslash."""

		def candidates(txt, fields):
			pieces = [piece.strip() for piece in re.split(r"[%_]", txt) if len(piece.strip()) >= 3]
			if not built or "\\" in txt or not pieces:
				return None

			return [
				row["name"]
				for row in self.tables.get("Item", [])
				if not row.get("has_variants")
				and not row.get("disabled")
				and all(
					any(piece.casefold() in str(row.get(f) or "").casefold() for f in fields)
					for piece in pieces
				)
			]

		self.outside[path] = candidates

	def get_list(self, doctype, **kwargs):
		self.reads.append(("get_list", doctype, kwargs))
		return self._rows(doctype, readable_only=True, **kwargs)

	def get_all(self, doctype, **kwargs):
		self.reads.append(("get_all", doctype, kwargs))
		return self._rows(doctype, readable_only=False, **kwargs)

	def _rows(
		self,
		doctype,
		*,
		readable_only,
		filters=(),
		or_filters=(),
		fields=None,
		order_by=None,
		limit_start=0,
		limit_page_length=None,
		as_list=False,
		pluck=None,
		**_options,
	):
		rows = [
			row
			for row in self.tables.get(doctype, [])
			if not (readable_only and (doctype, row["name"]) in self.hidden)
			and all(matches(row, field, operator, value) for _, field, operator, value in filters)
			and (not or_filters or any(matches(row, field, op, value) for _, field, op, value in or_filters))
		]
		if order_by:
			field, direction = order_by.split()
			rows.sort(key=lambda row: str(row.get(field) or "").casefold(), reverse=direction == "desc")
		end = None if not limit_page_length else limit_start + limit_page_length
		rows = rows[limit_start:end]
		if pluck:
			return [row.get(pluck) for row in rows]

		fields = fields or ["name"]
		if as_list:
			return [tuple(row.get(field) for field in fields) for row in rows]

		return [Row({field: row.get(field) for field in fields}) for row in rows]

	def has_permission(self, doctype, ptype="read", *_args, **_kwargs):
		return doctype not in self.denied

	def global_search(self, query, values, as_dict=False):
		"""MariaDB's answer to `match(content) against ('+jane* +gmail*' in boolean mode)` on `__global_search`: the rows of the
		DocType with, for each `+word*`, an indexed word that starts with it. The MyISAM FULLTEXT index holds the words of four
		letters or more (`ft_min_word_len`), the labels of the content too, but not a stopword of MyISAM's built-in list (here
		"best", one of its words). The limit is applied to the rows that match."""
		doctype, against, limit = values
		asked = [term.strip("+*") for term in against.split()]
		rows = []
		for hit in self.index:
			words = [
				word for word in re.split(r"\W+", hit["content"].lower()) if len(word) >= 4 and word != "best"
			]
			if hit["doctype"] == doctype and all(
				any(word.startswith(term) for word in words) for term in asked
			):
				rows.append({"name": hit["name"], "content": hit["content"]})

		return rows[:limit]

	@contextmanager
	def serving(self, *modules):
		"""Each of `modules` reads this site through its `frappe`."""
		frappe = mock.MagicMock(name="frappe")
		frappe.get_list.side_effect = self.get_list
		frappe.get_all.side_effect = self.get_all
		frappe.has_permission.side_effect = self.has_permission
		frappe.db.sql.side_effect = self.global_search
		frappe.get_meta.side_effect = lambda doctype: self.metas.get(doctype, Meta({}))
		frappe.PermissionError = PermissionError
		frappe.throw.side_effect = lambda message, exc=Exception, **_kwargs: (_ for _ in ()).throw(
			exc(message)
		)
		frappe.parse_json.side_effect = lambda value: value
		frappe.get_attr.side_effect = lambda path: self.outside[path]
		with mock.patch.multiple("hub_erp.search.rules", hook_functions=mock.DEFAULT) as hooks:
			hooks["hook_functions"].return_value = []
			patches = [mock.patch.object(module, "frappe", frappe) for module in modules]
			for patch in patches:
				patch.start()
			try:
				yield frappe
			finally:
				for patch in patches:
					patch.stop()
