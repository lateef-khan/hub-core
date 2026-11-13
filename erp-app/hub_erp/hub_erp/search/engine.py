# License: MIT
"""The one search engine: it finds the documents of a DocType by its search rule (`rules.py`, docs/search.md).

`find` asks each part of the rule in turn, and each part reads an index:

1. The number (the name): exact first, then from its start (`by_number`). A number that is exactly the text sorts before
   every longer number that starts with it, so one ordered read gives both.
2. Each field of `fields_prefix`, from its start (`by_field`).
3. The words, through Global Search (`words_matching`).
4. Each Link field of `linked`, when it points at a document that the linked DocType's rule finds (`by_link`).
5. The rule's own `index`, which finds the text anywhere in a value (`by_index`), such as ERPNext's Item Search Index, and
   the documents it leaves out by the start of their name.

The rows of the parts are joined in that order, each document once, and the page the caller asked for is cut from them. A
part is asked for no more rows than the page needs. Only an `index` matches the middle of a value: no other index can serve
it.

Every read is the caller's own (`frappe.get_list`: role permissions, User Permissions and `permission_query_conditions`),
with the caller's filters, so a Global Search hit is kept only when `get_list` gives it back too. A server caller that has
already scoped the read itself, such as the contractor portal, can pass `ignore_permissions` to read through `get_all`.
"""

import re

import frappe
from frappe import _

from hub_erp.search.rule import SearchRule
from hub_erp.search.rules import rule_of
from hub_erp.shared.like import like_contains, like_prefix

# The shortest word Global Search's FULLTEXT index holds on MariaDB (`ft_min_word_len`). A shorter word is checked on the values.
INDEXED_WORD = 4
# The most documents of a linked DocType that a search asks about, such as the customers whose name starts with the text.
LINKED_LIMIT = 50
# The most Global Search hits read. The caller's filters and rights come after, so the page's own limit would cut its documents.
WORDS_HITS_LIMIT = 1000
# The most documents an index leaves out that one search finds by the start of their name.
UNINDEXED_LIMIT = 1000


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

	parts = []
	if rule.number:
		parts.append(lambda limit: by_number(doctype, text, limit=limit, **asked))
	for field in rule.fields_prefix:
		parts.append(lambda limit, field=field: by_field(doctype, field, text, limit=limit, **asked))
	if rule.words and text:
		parts.append(lambda limit: [row for row, _ in words_matching(doctype, text, limit=limit, **asked)])
	for field, linked in rule.linked:
		parts.append(
			lambda limit, field=field, linked=linked: by_link(
				doctype, field, linked, text, limit=limit, **asked
			)
		)
	if rule.index:
		parts.append(lambda limit: by_index(doctype, text, rule, limit=limit, **asked))

	found = {}
	for part in parts:
		if len(found) >= wanted:
			break
		for row in part(wanted):
			found.setdefault(row["name"], row)

	return list(found.values())[start:wanted]


def by_number(doctype: str, text: str, *, filters=(), limit: int, **read) -> list[dict]:
	"""The documents whose name starts with `text`, in name order, so the one that is exactly `text` is first. The primary key
	serves it."""
	return _read(
		doctype,
		filters=[*filters, number_filter(doctype, text)],
		order_by="name asc",
		limit_page_length=limit,
		**read,
	)


def by_field(doctype: str, field: str, text: str, *, filters=(), limit: int, **read) -> list[dict]:
	"""The documents whose `field` starts with `text`, in that field's order. The field's index serves it. Empty text finds
	nothing: every document would match."""
	if not text:
		return []

	return _read(
		doctype,
		filters=[*filters, [doctype, field, "like", like_prefix(text)]],
		order_by=f"{field} asc",
		limit_page_length=limit,
		**read,
	)


def number_filter(doctype: str, text: str) -> list:
	"""The filter row of the documents whose name starts with `text`, for a caller that reads them with its own order and
	page, such as a list of orders searched by number."""
	return [doctype, "name", "like", like_prefix(text)]


def by_link(
	doctype: str,
	field: str,
	linked: str,
	text: str,
	*,
	filters=(),
	limit: int,
	ignore_permissions: bool = False,
	**read,
) -> list[dict]:
	"""The documents whose Link `field` points at one of the first `LINKED_LIMIT` documents of `linked` that its own rule
	finds by `text`. The linked documents are read with the same rights as the documents."""
	if not text:
		return []

	found = [
		row["name"]
		for row in find(linked, text, page_len=LINKED_LIMIT, ignore_permissions=ignore_permissions)
	]
	if not found:
		return []

	return _read(
		doctype,
		filters=[*filters, [doctype, field, "in", found]],
		limit_page_length=limit,
		ignore_permissions=ignore_permissions,
		**read,
	)


def by_index(doctype: str, text: str, rule: SearchRule, *, filters=(), limit: int, **read) -> list[dict]:
	"""The documents the rule's index finds (`index_names`), read again with the text: the name that is exactly the text,
	then the names that start with it, then the rest in name order. The read is on the primary key, as the index has
	already narrowed it."""
	names = index_names(doctype, text, rule=rule)
	if not names:
		return []

	within = [*filters, [doctype, "name", "in", names]]
	first = by_number(doctype, text, filters=within, limit=limit, **read)
	rest = _read(
		doctype,
		filters=within,
		or_filters=[[doctype, field, "like", like_contains(text)] for field in rule.index_fields],
		order_by="name asc",
		limit_page_length=limit,
		**read,
	)

	return first + rest


def index_names(doctype: str, text: str, fields=None, *, rule: SearchRule | None = None) -> list[str]:
	"""The names the rule's `index` gives for `text` in `fields` (the rule's `index_fields` when none): every document
	whose fields hold the text, and maybe a few more, so a caller reads them again with the text. When the name is asked,
	the documents the index leaves out (`unindexed`) whose name starts with the text are added. Empty when the text is
	shorter than the rule's fewest characters. When the index cannot answer, it gives none: nothing else stands in for it.
	Every caller reads the names again with its own rights, so they are read here with none."""
	rule = rule or rule_of(doctype)
	text = str(text or "").strip()
	if not rule or not rule.index or len(text) < rule.min_chars:
		return []

	fields = list(fields or rule.index_fields)
	found = list(frappe.get_attr(rule.index)(text, fields) or [])
	if rule.unindexed and "name" in fields:
		found += frappe.get_all(
			doctype,
			filters=[[doctype, "name", "like", like_prefix(text)]],
			or_filters=[[doctype, field, "=", value] for field, value in rule.unindexed],
			pluck="name",
			order_by="name asc",
			limit_page_length=UNINDEXED_LIMIT,
		)

	return list(dict.fromkeys(found))


def words_matching(doctype: str, text: str, *, filters=(), limit: int, **read) -> list[tuple[dict, str]]:
	"""The documents with every word of `text` at the start of a word of one value they hold in Global Search, each with that
	value: `(row, value)`.

	The FULLTEXT index is asked for every word it holds (`INDEXED_WORD` letters or more) as a word start, all required
	(`+jane* +gmail*`), so a common word does not fill the rows before the document typed is reached. The longest word is also
	asked alone, and its hits are added: MyISAM leaves its stopwords ("best", "next", "well", ...) out of the index, so a
	document with one of them fails the query that requires it. Every word is then checked here on the values, without the
	`Label : ` that Global Search puts in front of each. A hit is kept only when the caller's own read gives it back, with the
	caller's filters and rights, so Global Search is read up to `WORDS_HITS_LIMIT` hits and the read keeps `limit`. Global
	Search is filled up to 15 minutes after a save."""
	words = words_of(text)
	if not words:
		return []

	asked = [word for word in words if len(word) >= INDEXED_WORD] or [max(words, key=len)]
	hits_limit = max(limit, WORDS_HITS_LIMIT)
	hits = {}
	for terms in dict.fromkeys([tuple(asked), (max(asked, key=len),)]):
		for hit in frappe.db.sql(
			"""select name, content from `__global_search`
			where doctype = %s and match(content) against (%s in boolean mode)
			limit %s""",
			(doctype, " ".join(f"+{word}*" for word in terms), hits_limit),
			as_dict=True,
		):
			hits.setdefault(hit["name"], hit)

	having = {}
	for name, hit in hits.items():
		values = [part.split(" : ", 1)[-1].strip() for part in (hit["content"] or "").split("|||")]
		matched = [value for value in values if starts_every_word(value, words)]
		if matched:
			having[name] = matched[0]
	if not having:
		return []

	rows = _read(
		doctype,
		filters=[*filters, [doctype, "name", "in", list(having)]],
		limit_page_length=limit,
		**read,
	)
	return [(row, having[row["name"]]) for row in rows]


def words_of(text: str) -> list[str]:
	return re.findall(r"\w+", text.lower())


def starts_every_word(content: str, words: list[str]) -> bool:
	"""True when each of `words` is the start of a word of `content`."""
	in_content = words_of(content)
	return all(any(word.startswith(start) for word in in_content) for start in words)


def _read(doctype: str, *, ignore_permissions: bool = False, **kwargs) -> list[dict]:
	"""The caller's own read (`get_list`), or none when the caller may not search the DocType. A server caller that has scoped
	the read itself reads through `get_all`."""
	if ignore_permissions:
		return frappe.get_all(doctype, **kwargs)
	if not frappe.has_permission(doctype, "select"):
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
	"""Frappe reads `search_fields` as comma-separated names with the spaces around each one dropped."""
	return [name.strip() for name in search_fields.split(",") if name.strip()]


def shown_fields(meta, searchfield: str | None = None) -> list[str]:
	"""The name, the title field, the field searched by and the search fields, each once, as Frappe's own search shows them
	(`get_std_fields_list`), without the ones the DocType does not have."""
	wanted = ["name", meta.title_field, searchfield, *split_fields(meta.search_fields or "")]

	return [
		name
		for name in dict.fromkeys(field for field in wanted if field)
		if name == "name" or meta.has_field(name)
	]
