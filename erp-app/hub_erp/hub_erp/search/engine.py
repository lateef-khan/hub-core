# License: MIT
"""The one search engine: it finds the documents of a DocType by its search rule (`rules.py`, docs/erp-app/search/how-it-finds.md).

`find` asks each part of the rule in turn, and each part is one condition on the DocType's own table:

1. The number (the name): exact first, then from its start. A number that is exactly the text sorts before every longer
   number that starts with it, so one ordered read gives both.
2. Each field of `fields_prefix`, from its start.
3. The words, through Global Search's FULLTEXT index (`words_condition`).
4. Each Link field of `linked`, when it points at a document that the linked DocType's rule finds (`link_condition`).
5. Each linking record of `through`, when it holds the document and a document that the linked DocType's rule finds
   (`through_condition`).
6. The rule's own `index`, which finds the text anywhere in a value, such as the ERP's Item Search Index, and the
   documents it leaves out by the start of their name. When it cannot answer, the table is read for the page only.

The rows of the parts are joined in that order, each document once, and the page the caller asked for is cut from them. A
part is asked for no more rows than the page needs, and a part the page is already full of is not asked at all. Only an
`index` matches the middle of a value: no other index can serve it.

A caller that builds its own query holds the index part as a sub-query (`index_names_query`) in place of a list of names, so
the fallback of 6 lives only here.

Every read is the caller's own (`frappe.get_list`: role permissions, User Permissions and `permission_query_conditions`),
with the caller's filters. A part that needs another table's documents (the words in Global Search, the linked documents,
a linking record) is a sub-query inside that same read, so the database applies the caller's filters, rights and page to
the whole question at once and no fixed list cuts it short. A server caller that has already scoped the read itself, such
as the contractor portal, can pass `ignore_permissions` to read through `get_all`.
"""

import re
from collections.abc import Iterator
from functools import reduce
from operator import or_

import frappe
from frappe import _
from frappe.query_builder.functions import Match

from hub_erp.search.rule import SearchRule, Through
from hub_erp.search.rules import rule_of
from hub_erp.search.stopwords import STOPWORDS
from hub_erp.shared.like import like_contains, like_prefix

# The shortest word Global Search's FULLTEXT index holds on MariaDB (`ft_min_word_len`). A shorter word, like a stopword, is
# left out of the question. When every word is left out, the longest one is asked, as the start of a word.
INDEXED_WORD = 4
GLOBAL_SEARCH = "__global_search"
GLOBAL_SEARCH_SEPARATOR = "|||"


def find(
	doctype: str,
	txt: str | None,
	filters=None,
	start: int = 0,
	page_len: int | None = None,
	fields: list[str] | None = None,
	*,
	rule: SearchRule | None = None,
	ignore_permissions: bool = False,
	**read,
) -> list[dict]:
	"""The page of `doctype`'s documents that `txt` finds by the rule, with `fields` (the name when none). `filters` are the
	caller's, as a dict or as filter rows. `read` goes to each `get_list` (`reference_doctype`, `ignore_user_permissions`)."""
	rule = rule or rule_of(doctype)
	if rule is None:
		frappe.throw(_("{0} has no search rule.").format(doctype))

	text = str(txt or "").strip()
	wanted = start + (page_len or rule.page_len)
	asked = {
		"filters": as_filter_list(doctype, filters),
		"fields": fields or ["name"],
		"ignore_permissions": ignore_permissions,
		**read,
	}

	found = {}
	for condition, order_by in parts_of(doctype, text, rule, ignore_permissions=ignore_permissions):
		if len(found) >= wanted:
			break

		rows = _read(
			doctype,
			**{
				**asked,
				"filters": [*asked["filters"], condition],
				"limit_page_length": wanted,
				**({"order_by": order_by} if order_by else {}),
			},
		)
		for row in rows:
			found.setdefault(row["name"], row)

	return list(found.values())[start:wanted]


def parts_of(
	doctype: str, text: str, rule: SearchRule, *, ignore_permissions: bool = False
) -> Iterator[tuple[object, str | None]]:
	"""The parts of `rule` for `text`, in the order they are asked: each a condition on `doctype`'s table and the order its
	rows come in (None for the database's own). A part is made when the reader gets to it, so the call to an outside index
	waits until the parts before it have not filled the page."""
	table = frappe.qb.DocType(doctype)
	if rule.number:
		yield number_condition(table, text), "name asc"

	if text:
		for field in rule.fields_prefix:
			yield table[field].like(like_prefix(text)), f"{field} asc"

	if rule.words and (condition := words_condition(doctype, table, text)) is not None:
		yield condition, None

	for field, linked in rule.linked:
		if (condition := link_condition(table, field, linked, text, ignore_permissions)) is not None:
			yield condition, None

	for linking in rule.through:
		if (condition := through_condition(table, linking, text, ignore_permissions)) is not None:
			yield condition, None

	if rule.index and len(text) >= rule.min_chars:
		yield from index_parts(table, text, rule)


def number_condition(table, text: str):
	"""The documents whose name starts with `text`. The primary key serves it."""
	return table["name"].like(like_prefix(text))


def by_number(doctype: str, text: str, *, filters=(), limit: int, **read) -> list[dict]:
	"""The documents whose name starts with `text`, in name order, so the one that is exactly `text` is first. The primary key
	serves it."""
	return _read(
		doctype,
		filters=[*filters, number_condition(frappe.qb.DocType(doctype), text)],
		order_by="name asc",
		limit_page_length=limit,
		**read,
	)


def number_filter(doctype: str, text: str) -> list:
	"""The filter row of the documents whose name starts with `text`, for a caller that reads them with its own order and
	page, such as a list of orders searched by number."""
	return [doctype, "name", "like", like_prefix(text)]


def words_condition(doctype: str, table, text: str):
	"""The documents of `doctype` that Global Search's FULLTEXT index finds by the words of `text`, as a condition on `table`:
	its name is among the hits of a sub-query. Every word of `INDEXED_WORD` letters or more must start a word of the document's
	Global Search text, in one value or in several (`+jane* +gmail*`); a shorter word is left out, and so is a word of
	MyISAM's stopword list (`STOPWORDS`: "best", "next", "well", ...), which the index does not hold. When every word is left
	out, the longest is asked. None when `text` has no word.

	The index holds the words of the document, and the labels of its values too (`Customer Name : Jane`), so the label's
	words match as well. Global Search is filled up to 15 minutes after a save."""
	asked = asked_words(text)
	if asked is None:
		return None

	hits = frappe.qb.Table(GLOBAL_SEARCH)

	return table["name"].isin(
		frappe.qb.from_(hits)
		.select(hits["name"])
		.where(hits["doctype"] == doctype)
		.where(Match(hits["content"]).Against(asked))
	)


def asked_words(text: str) -> str | None:
	"""The words of `text` that Global Search's FULLTEXT index is asked for (`words_condition`), for `AGAINST ('+<words>*' IN
	BOOLEAN MODE)`: `jane* +gmail`. None when `text` has no word."""
	words = words_of(text)
	if not words:
		return None

	asked = [word for word in words if len(word) >= INDEXED_WORD and word not in STOPWORDS] or [
		max(words, key=len)
	]

	# The framework's `Match` writes `AGAINST ('+<text>*' IN BOOLEAN MODE)`, so the words go in joined by `* +`.
	return "* +".join(asked)


def link_condition(table, field: str, linked: str, text: str, ignore_permissions: bool = False):
	"""The documents whose Link `field` points at a document of `linked` that its own rule finds by `text`, as a condition on
	`table`. The linked documents are read with the same rights as the documents. None when there is no text, or the caller
	may not search `linked`."""
	if not text:
		return None

	found = names_found(linked, text, ignore_permissions=ignore_permissions)

	return None if found is None else table[field].isin(found)


def through_condition(table, linking: Through, text: str, ignore_permissions: bool = False):
	"""The documents whose name is held by a linking record (`linking.record`) that also holds the name of a document of
	`linking.linked` that its own rule finds by `text`, as a condition on `table`. The linking record is read past rights, as
	it only ties the two documents; the documents keep theirs. None when there is no text, or the caller may not search
	`linking.linked`."""
	if not text:
		return None

	found = names_found(linking.linked, text, ignore_permissions=ignore_permissions)
	if found is None:
		return None

	record = frappe.qb.DocType(linking.record)
	rows = frappe.get_all(
		linking.record,
		filters=[
			*([linking.record, field, "=", value] for field, value in linking.where),
			record[linking.linked_field].isin(found),
		],
		fields=[linking.field],
		run=False,
	)

	return table["name"].isin(rows)


def condition_of(
	doctype: str, text: str, rule: SearchRule | None = None, *, ignore_permissions: bool = False
):
	"""Every part of `rule` (the DocType's own when none) for `text` as one condition on the DocType's table: a document is
	found when any part finds it. None when the rule has no part for `text`. A caller that reads the documents with its own
	order, page and filters puts this in the read's filters."""
	rule = rule or rule_of(doctype)
	if rule is None:
		frappe.throw(_("{0} has no search rule.").format(doctype))

	conditions = [
		condition
		for condition, _order in parts_of(doctype, text, rule, ignore_permissions=ignore_permissions)
	]

	return reduce(or_, conditions) if conditions else None


def names_found(doctype: str, text: str, rule: SearchRule | None = None, *, ignore_permissions: bool = False):
	"""The names of the documents of `doctype` that the rule (the DocType's own when none) finds by `text`, as a query for
	another query to hold (a sub-query, `run=False`), read with the caller's rights. None when the caller may not search
	`doctype`, or the rule has no part for `text`."""
	if not _may_search(doctype, ignore_permissions):
		return None

	condition = condition_of(doctype, text, rule, ignore_permissions=ignore_permissions)
	if condition is None:
		return None

	read = frappe.get_all if ignore_permissions else frappe.get_list

	return read(doctype, filters=[condition], fields=["name"], run=False)


def index_parts(
	table, text: str, rule: SearchRule, fields: list[str] | None = None
) -> Iterator[tuple[object, str | None]]:
	"""The parts of the rule's `index` (the caller has checked the fewest characters) in `fields` (the rule's `index_fields`
	when none): the names the index gives, read again with the text, and the documents it leaves out by the start of their
	name. The name is only asked when `fields` holds it.

	With the index's names: the documents whose name starts with the text (the exact name first), then the rest of them that
	hold the text anywhere in a field, in name order. A document the index leaves out (`unindexed`) is among the first.

	When the index cannot answer (it gives None), the table is read for the page only, as the ERP's own Item box does: the
	name from its start (the exact name first), each other field from its start, then the text anywhere in them, in name
	order."""
	fields = list(fields or rule.index_fields)
	by_name = "name" in fields
	names = frappe.get_attr(rule.index)(text, fields)
	starts = number_condition(table, text)
	if names is None:
		if by_name:
			yield starts, "name asc"

		for field in (field for field in fields if field != "name"):
			yield table[field].like(like_prefix(text)), f"{field} asc"

		yield contains_condition(table, fields, text), "name asc"
		return

	indexed = table["name"].isin(list(dict.fromkeys(names))) if names else None
	left_out = left_out_condition(table, rule) if by_name else None
	first = [condition for condition in (indexed, left_out) if condition is not None]
	if first and by_name:
		yield starts & reduce(or_, first), "name asc"
	if indexed is not None:
		yield indexed & contains_condition(table, fields, text), "name asc"


def left_out_condition(table, rule: SearchRule):
	"""The documents the rule's index leaves out (`unindexed`): any one of its `(field, value)` pairs. None when it has none."""
	conditions = [table[field] == value for field, value in rule.unindexed]

	return reduce(or_, conditions) if conditions else None


def contains_condition(table, fields: list[str], text: str):
	"""The documents that hold `text` anywhere in any of `fields`. No index serves it: the database reads the rows in the
	order of the read, until the page is full."""
	return reduce(or_, [table[field].like(like_contains(text)) for field in fields])


def index_names_query(doctype: str, text: str, fields=None, *, rule: SearchRule | None = None):
	"""The names of the documents of `doctype` that the rule's `index` finds for `text` in `fields` (the rule's `index_fields`
	when none), as a query for another query to hold (a sub-query, `run=False`): the index's names read again with the text,
	the documents the index leaves out (`unindexed`) whose name starts with the text, and, when the index cannot answer, the
	documents whose fields hold the text read from the table (`index_parts`). It finds nothing when the text is shorter than
	the rule's fewest characters. The documents are read past rights: the caller's own read, that holds this query, applies
	its own. A caller that writes its own SQL takes the query's `walk()`, the text and the values it binds."""
	rule = rule or rule_of(doctype)
	text = str(text or "").strip()
	table = frappe.qb.DocType(doctype)
	conditions = []
	if rule and rule.index and len(text) >= rule.min_chars:
		conditions = [condition for condition, _order in index_parts(table, text, rule, fields)]

	# No document has a blank name, so a text the index finds nothing for finds nothing.
	condition = reduce(or_, conditions) if conditions else table["name"].isin([""])

	return frappe.get_all(doctype, filters=[condition], fields=["name"], run=False)


def words_matching(doctype: str, text: str, *, filters=(), limit: int, **read) -> list[tuple[dict, str]]:
	"""The documents that Global Search's FULLTEXT index finds by the words of `text` (`words_condition`), in the caller's own
	read with the caller's `filters` and a page of `limit`, each with the value to show for it: `(row, value)`. The value is
	the one of the document's Global Search values (without the `Label : ` in front of it) that starts the most words, read
	for the page's documents only."""
	words = words_of(text)
	condition = words_condition(doctype, frappe.qb.DocType(doctype), text)
	if condition is None:
		return []

	rows = _read(doctype, filters=[*filters, condition], limit_page_length=limit, **read)
	if not rows:
		return []

	contents = {
		hit["name"]: hit["content"]
		for hit in frappe.db.sql(
			f"select name, content from `{GLOBAL_SEARCH}` where doctype = %s and name in %s",
			(doctype, tuple(row["name"] for row in rows)),
			as_dict=True,
		)
	}

	return [(row, shown_value(contents.get(row["name"]), words)) for row in rows]


def words_of(text: str) -> list[str]:
	return re.findall(r"\w+", text.lower())


def shown_value(content: str | None, words: list[str]) -> str:
	"""The value of a document's Global Search `content` ("Label : value ||| Label : value") that starts the most of `words`,
	the first when they tie, without its label."""
	values = [part.split(" : ", 1)[-1].strip() for part in (content or "").split(GLOBAL_SEARCH_SEPARATOR)]

	return max(values, key=lambda value: started_words(value, words))


def started_words(content: str, words: list[str]) -> int:
	"""How many of `words` are the start of a word of `content`."""
	in_content = words_of(content)

	return sum(any(word.startswith(start) for word in in_content) for start in words)


def _may_search(doctype: str, ignore_permissions: bool) -> bool:
	return ignore_permissions or bool(frappe.has_permission(doctype, "select"))


def _read(doctype: str, *, ignore_permissions: bool = False, **kwargs) -> list[dict]:
	"""The caller's own read (`get_list`), or none when the caller may not search the DocType. A server caller that has scoped
	the read itself reads through `get_all`."""
	if ignore_permissions:
		return frappe.get_all(doctype, **kwargs)
	if not _may_search(doctype, ignore_permissions):
		return []

	return frappe.get_list(doctype, **kwargs)


def as_filter_list(doctype: str, filters) -> list:
	"""The caller's filters as `[doctype, field, operator, value]` rows: a dict is `{field: value}` or `{field: [operator, value]}`."""
	if not filters:
		return []
	if isinstance(filters, dict):
		return [
			[doctype, field, *(value if isinstance(value, list | tuple) else ("=", value))]
			for field, value in filters.items()
		]
	return list(filters)


def split_fields(search_fields: str) -> list[str]:
	"""The framework reads `search_fields` as comma-separated names with the spaces around each one dropped."""
	return [name.strip() for name in search_fields.split(",") if name.strip()]


def shown_fields(meta, searchfield: str | None = None) -> list[str]:
	"""The name, the title field, the field searched by and the search fields, each once, as the framework's own search shows them
	(`get_std_fields_list`), without the ones the DocType does not have."""
	wanted = ["name", meta.title_field, searchfield, *split_fields(meta.search_fields or "")]

	return [
		name
		for name in dict.fromkeys(field for field in wanted if field)
		if name == "name" or meta.has_field(name)
	]
