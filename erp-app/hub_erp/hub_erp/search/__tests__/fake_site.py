# License: MIT
"""An in-memory site for the search tests: tables of rows, what the caller may read, Global Search's index, and the answers
MariaDB gives to the reads the engine makes, sub-queries included (`QueryBuilder`)."""

import re
from collections.abc import Callable
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock


class Row(dict):
	"""A row as the framework gives it (`frappe._dict`): read by key or by attribute."""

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


class Condition:
	"""A condition of the framework's query builder (`table[field].like(...)`, `.isin(...)`, `==`, joined with `|` and `&`): it holds
	for a row or not."""

	def __init__(self, holds: Callable[[Row], bool], *, subquery: bool = False):
		self.holds = holds
		# True when the condition asks another query (`isin(query)`), which a test that lists rows by hand has to run.
		self.subquery = subquery

	def __or__(self, other):
		return Condition(
			lambda row: self.holds(row) or other.holds(row), subquery=self.subquery or other.subquery
		)

	def __and__(self, other):
		return Condition(
			lambda row: self.holds(row) and other.holds(row), subquery=self.subquery or other.subquery
		)


class Query:
	"""A query that another query holds (`isin(query)`, `run=False`): the values of its one field, read when the other
	query is."""

	def __init__(self, values: Callable[[], list], doctype: str | None = None):
		self.names = values
		self.doctype = doctype

	def walk(self) -> tuple[str, dict]:
		"""What the framework gives a caller that writes its own SQL: the sub-query's text and the values it binds. The fake site
		has the values the query finds already, so it binds them as one list of the DocType's names."""
		names = tuple(self.names())

		return f"SELECT `name` FROM `tab{self.doctype}` WHERE `name` IN %(param1)s", {"param1": names}


class Field:
	def __init__(self, name: str):
		self.name = name

	__hash__ = object.__hash__

	def like(self, pattern: str) -> Condition:
		return Condition(lambda row: like(row.get(self.name), pattern))

	def isin(self, values) -> Condition:
		asks_a_query = hasattr(values, "names")

		return Condition(
			lambda row: row.get(self.name) in (values.names() if asks_a_query else values),
			subquery=asks_a_query,
		)

	def __eq__(self, value) -> Condition:
		return Condition(lambda row: matches(row, self.name, "=", value))


class Table:
	def __init__(self, name: str):
		self.name = name

	def __getitem__(self, field: str) -> Field:
		return Field(field)


class Select(Query):
	"""`frappe.qb.from_(table).select(field).where(condition)...`: the field of each row of the table that holds every condition."""

	def __init__(self, rows: Callable[[], list]):
		self.rows, self.field, self.conditions = rows, None, []
		super().__init__(self.read)

	def select(self, field: Field):
		self.field = field.name

		return self

	def where(self, condition: Condition):
		self.conditions.append(condition)

		return self

	def read(self) -> list:
		return [
			row.get(self.field) for row in self.rows() if all(each.holds(row) for each in self.conditions)
		]


class QueryBuilder:
	"""`frappe.qb`: tables, and `from_` over the rows `rows_of(table name)` gives."""

	def __init__(self, rows_of: Callable[[str], list]):
		self.rows_of = rows_of

	def DocType(self, name: str) -> Table:
		return Table(name)

	Table = DocType

	def from_(self, table: Table) -> Select:
		return Select(lambda: self.rows_of(table.name))


def full_text_match(field: Field):
	"""The framework's `Match(field).Against(text)`: MariaDB's `MATCH(field) AGAINST ('+<text>*' IN BOOLEAN MODE)`, so each `+word*`
	needs an indexed word that starts with it. The MyISAM FULLTEXT index holds the words of four letters or more
	(`ft_min_word_len`), the labels of the content too, but not a stopword of MyISAM's built-in list (here "best", one of
	its words)."""

	def against(text: str) -> Condition:
		asked = [term.strip("+*") for term in f"+{text}*".split()]

		def holds(row) -> bool:
			words = [
				word
				for word in re.split(r"\W+", str(row.get(field.name) or "").lower())
				if len(word) >= 4 and word != "best"
			]

			return all(any(word.startswith(term) for word in words) for term in asked)

		return Condition(holds)

	return SimpleNamespace(Against=against)


def holds_filter(row: Row, each) -> bool:
	"""One of a read's filters, held by `row`: a filter row `[doctype, field, operator, value]`, or a query builder condition."""
	if isinstance(each, Condition):
		return each.holds(row)

	return matches(row, each[1], each[2], each[3])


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
		# Global Search's rows: {doctype, name, content}, the content as the framework writes it ("Label : value ||| ...").
		self.index: list[dict] = []
		self.reads: list[tuple[str, str, dict]] = []
		# The outside indexes of the rules (`SearchRule.index`), by their dotted path.
		self.outside: dict[str, object] = {}

	def add(self, doctype: str, name: str, **values) -> None:
		self.tables.setdefault(doctype, []).append(Row(name=name, **values))

	def indexed(self, doctype: str, name: str, *values: str) -> None:
		self.index.append({"doctype": doctype, "name": name, "content": " ||| ".join(values)})

	def item_search_index(self, path: str, *, built: bool = True) -> None:
		"""The ERP's Item Search Index (erpnext/stock/doctype/item/item_search.py, `get_item_search_candidates`) at `path`. A
		trigram index finds each piece of the text between `%` and `_` of three letters or more anywhere in an Item's
		fields, ignoring case, so it gives a superset of the Items that hold the text as typed. Like the ERP's, it leaves out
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
		return self._read(doctype, "get_list", readable_only=True, **kwargs)

	def get_all(self, doctype, **kwargs):
		return self._read(doctype, "get_all", readable_only=False, **kwargs)

	def _read(self, doctype, reader, *, run=True, **kwargs):
		"""A read, or with `run=False` the query another query holds: its first field's values, read when that query is."""
		if not run:
			field = (kwargs.get("fields") or ["name"])[0]

			return Query(lambda: [row.get(field) for row in self._rows(doctype, **kwargs)], doctype)

		self.reads.append((reader, doctype, kwargs))

		return self._rows(doctype, **kwargs)

	def rows_of(self, table: str) -> list:
		"""The rows `qb.from_` reads: Global Search's, or a DocType's."""
		return self.index if table == "__global_search" else self.tables.get(table, [])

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
			and all(holds_filter(row, each) for each in filters)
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

	def global_search_values(self, query, values, as_dict=False):
		"""The answer to `select name, content from __global_search where doctype = %s and name in %s`: the rows of those
		documents."""
		doctype, names = values

		return [
			{"name": hit["name"], "content": hit["content"]}
			for hit in self.index
			if hit["doctype"] == doctype and hit["name"] in names
		]

	@contextmanager
	def serving(self, *modules):
		"""Each of `modules` reads this site through its `frappe`."""
		frappe = mock.MagicMock(name="frappe")
		frappe.get_list.side_effect = self.get_list
		frappe.get_all.side_effect = self.get_all
		frappe.has_permission.side_effect = self.has_permission
		frappe.db.sql.side_effect = self.global_search_values
		frappe.qb = QueryBuilder(self.rows_of)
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
			patches += [
				mock.patch.object(module, "Match", full_text_match)
				for module in modules
				if hasattr(module, "Match")
			]
			for patch in patches:
				patch.start()
			try:
				yield frappe
			finally:
				for patch in patches:
					patch.stop()
