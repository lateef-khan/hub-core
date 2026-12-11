# License: MIT
"""The one search box of a list (docs/erp-app/search/list-search.md): it finds the list's documents that the text names, and
the documents that a found document of another DocType points at, through the fields that its field list says point at the
list's DocType. It reads only what Global Search Settings turn on, so a DocType an admin turns on later is searched with no
code. The time cap and the most rows are the owner's: a search stops at 500 documents or 1 second, whichever comes first.
"""

from collections.abc import Iterator

import frappe
from frappe import _
from frappe.desk.doctype.global_search_settings.global_search_settings import get_doctypes_for_global_search
from frappe.utils import cstr

from hub_erp.search import engine
from hub_erp.search.types.pointer import Pointer
from hub_erp.shared.phone import home_region, normalize

# The fewest characters a search asks with: two letters cost up to 6 s on a site of 3.8 million Global Search rows.
MIN_CHARS = 3
# The most documents a search finds, and the most Global Search rows it reads.
MOST_FOUND = 500
# The documents of each DocType whose name starts with the text.
NAME_PAGE = 50
# The DocTypes whose list gets the box, as a company app names them in its hooks.py
# (`hub_erp_list_search_box = ["Customer", "Sales Order"]`).
SEARCH_BOX_HOOK = "hub_erp_list_search_box"


def lists_with_box() -> list[str]:
	"""The DocTypes whose list shows the search box in place of its filter row: those an app names (`SEARCH_BOX_HOOK`) that
	Global Search Settings turn on. With no app naming a DocType, no list has the box."""
	named = set(frappe.get_hooks(SEARCH_BOX_HOOK))

	return [doctype for doctype in get_doctypes_for_global_search() if doctype in named]


@frappe.whitelist()
def find(doctype: str, text: str) -> dict:
	"""The documents of `doctype` that `text` finds, as `{names, why, too_many}`: `why` gives, for each name, what found it
	(`{"value": ...}` for a value of its own, `{"doctype", "name"}` for a document that points at it). `too_many` is true when
	the search stopped at its cap. Every document is read with the caller's rights."""
	if doctype not in lists_with_box() or not frappe.has_permission(doctype, "read"):
		frappe.throw(_("This list has no search box."), frappe.PermissionError)

	text = cstr(text).strip()
	if len(text) < MIN_CHARS:
		return {"names": [], "why": {}, "too_many": False}

	pointers = pointers_to(doctype)
	words = searched_words(text)
	hits, too_many = global_search_hits(words, [doctype, *{pointer.source for pointer in pointers}])
	found: dict[str, list[dict]] = {}
	for name, why in found_pairs(doctype, text, words, hits, pointers):
		if name not in found and len(found) == MOST_FOUND:
			too_many = True
			break
		reasons = found.setdefault(name, [])
		if why and why not in reasons:
			reasons.append(why)

	if not found:
		return {"names": [], "why": {}, "too_many": too_many}

	readable = set(
		frappe.get_list(
			doctype, filters=[[doctype, "name", "in", list(found)]], pluck="name", limit_page_length=0
		)
	)
	names = [name for name in found if name in readable]

	return {"names": names, "why": {name: found[name] for name in names if found[name]}, "too_many": too_many}


def found_pairs(
	doctype: str, text: str, words: str, hits: dict[str, dict[str, str]], pointers: list[Pointer]
) -> Iterator[tuple[str, dict | None]]:
	"""Each document of `doctype` that the search finds, with what found it: its own name or words first, then the documents
	that point at it. `words` is what Global Search was asked for (`searched_words`)."""
	own = hits.get(doctype, {})
	for row in matching(doctype, text, own, ["name"]):
		content = own.get(row.name)
		yield row.name, ({"value": engine.shown_value(content, engine.words_of(words))} if content else None)

	by_source: dict[str, list[Pointer]] = {}
	for pointer in pointers:
		by_source.setdefault(pointer.source, []).append(pointer)
	for source, its in by_source.items():
		yield from pointed_at(doctype, text, source, hits.get(source, {}), its)


def searched_words(text: str) -> str:
	"""What Global Search is asked for: `text`, or for a phone number the national number of its stored form, which
	Global Search holds as one word (`+1-5125550142` is `+1` and `5125550142`, see `shared/phone.py`). A number typed
	any way, `(512) 555-0142` or Chatwoot's `+15125550142`, is read in the country of System Settings when it has no
	country code. Text with a letter, or that is no valid number (the start of a number, `512555`), is asked as typed."""
	if any(char.isalpha() for char in text):
		return text

	stored = normalize(text, home_region())
	return stored.split("-", 1)[1].split(",")[0] if stored else text


def pointers_to(doctype: str) -> list[Pointer]:
	"""The fields of the other DocTypes that Global Search Settings turn on and the caller may read that point at a document
	of `doctype`: Link fields to it, and Dynamic Link fields, on the document and on its child tables' rows. A field of
	`doctype` itself is left out: its own documents are found directly."""
	readable = set(frappe.get_user().get_can_read())
	pointers: list[Pointer] = []
	for source in get_doctypes_for_global_search():
		if source == doctype or source not in readable:
			continue

		meta = frappe.get_meta(source)
		pointers += fields_pointing(meta.fields, doctype, source)
		for table in meta.get_table_fields():
			pointers += fields_pointing(frappe.get_meta(table.options).fields, doctype, source, table.options)

	return list(dict.fromkeys(pointers))


def fields_pointing(fields, doctype: str, source: str, child: str | None = None) -> list[Pointer]:
	"""The fields of `fields` that can hold a name of `doctype`. A Dynamic Link field's `options` names the field that holds
	its DocType."""
	return [
		Pointer(source, df.fieldname, df.options if df.fieldtype == "Dynamic Link" else None, child)
		for df in fields
		if not df.is_virtual
		and ((df.fieldtype == "Link" and df.options == doctype) or df.fieldtype == "Dynamic Link")
	]


def global_search_hits(text: str, doctypes: list[str]) -> tuple[dict[str, dict[str, str]], bool]:
	"""Global Search's rows of `doctypes` that hold every word of `text` (`engine.asked_words`), as `{doctype: {name:
	content}}`, in one read of at most `MOST_FOUND` rows, and whether the read stopped at its cap. With no order the read
	ends at the cap: ordered by rank, it reads every match first (5.6 s for "john" on that site)."""
	asked = engine.asked_words(text)
	if asked is None:
		return {}, False

	try:
		rows = frappe.db.sql(
			"""set statement max_statement_time=1 for
			select doctype, name, content from `__global_search`
			where match(content) against (%s in boolean mode) and doctype in %s
			limit %s""",
			(f"+{asked}*", tuple(doctypes), MOST_FOUND),
			as_dict=True,
		)
	except Exception as error:
		if not frappe.db.is_statement_timeout(error):
			raise
		return {}, True

	hits: dict[str, dict[str, str]] = {}
	for row in rows:
		hits.setdefault(row["doctype"], {})[row["name"]] = row["content"]

	return hits, len(rows) == MOST_FOUND


def matching(doctype: str, text: str, hit_names, fields: list[str]) -> list:
	"""The documents of `doctype` the caller may read whose name starts with `text` (`NAME_PAGE` at most, by the primary
	key), and those among `hit_names`, each once, with `fields`."""
	rows = frappe.get_list(
		doctype,
		filters=[engine.number_condition(frappe.qb.DocType(doctype), text)],
		fields=fields,
		order_by="name asc",
		limit_page_length=NAME_PAGE,
	)
	if hit_names:
		rows += frappe.get_list(
			doctype,
			filters=[[doctype, "name", "in", list(hit_names)]],
			fields=fields,
			limit_page_length=0,
		)

	return list({row.name: row for row in rows}.values())


def pointed_at(
	doctype: str, text: str, source: str, hits: dict[str, str], pointers: list[Pointer]
) -> Iterator[tuple[str, dict]]:
	"""The documents of `doctype` that the found documents of `source` point at through `pointers`, each with the source
	document that points at it."""
	own_fields = [pointer for pointer in pointers if pointer.child is None]
	fields = ["name", *dict.fromkeys(name for pointer in own_fields for name in names_read(pointer))]
	rows = matching(source, text, hits, fields)
	for row in rows:
		for pointer in own_fields:
			if row.get(pointer.field) and holds_doctype(row, pointer, doctype):
				yield row[pointer.field], {"doctype": source, "name": row.name}

	for pointer in pointers:
		if pointer.child is None or not rows:
			continue

		filters = [
			[pointer.child, "parenttype", "=", source],
			[pointer.child, "parent", "in", [row.name for row in rows]],
			[pointer.child, pointer.field, "is", "set"],
		]
		if pointer.type_field:
			filters.append([pointer.child, pointer.type_field, "=", doctype])
		lines = frappe.get_all(
			pointer.child, filters=filters, fields=["parent", *names_read(pointer)], limit_page_length=0
		)
		for line in lines:
			if holds_doctype(line, pointer, doctype):
				yield line[pointer.field], {"doctype": source, "name": line.parent}


def names_read(pointer: Pointer) -> list[str]:
	return [pointer.field, pointer.type_field] if pointer.type_field else [pointer.field]


def holds_doctype(row, pointer: Pointer, doctype: str) -> bool:
	"""Whether the field of `pointer` in `row` names a document of `doctype`: always for a Link field, and for a Dynamic Link
	field when its type field holds `doctype`."""
	return pointer.type_field is None or row.get(pointer.type_field) == doctype
