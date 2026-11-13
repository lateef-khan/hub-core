# License: MIT
"""How one DocType is found: its search rule (docs/search.md)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchRule:
	"""How the search engine (`engine.find`) finds the documents of `doctype`. Each part reads an index:

	- `number`: the document's name (its number), exact first, then from its start (`name like 'text%'`, the primary key).
	- `fields_prefix`: fields with an index, each matched from its start, such as a Task's `serial_no`.
	- `words`: the start of each word, through Global Search's FULLTEXT index, for names, emails and the like. It finds
	  what the DocType puts in Global Search, its name too when it shows the name there.
	- `linked`: `(field, DocType)` pairs. A document is found when its Link `field` points at a document that the linked
	  DocType's own rule finds, such as a Task by its customer's name. The Link field needs an index.
	- `index`: the dotted path of an index that finds the text anywhere in `index_fields`, the middle of a word too, such
	  as ERPNext's Item Search Index. It is called as `index(text, fields)` and gives the names that may hold the text,
	  or None when it cannot answer (it is off, not built yet, or the text is too short or too common). The names are
	  read again with the text, so a typed `%` or `_` is matched as typed.
	- `unindexed`: `(field, value)` pairs of the documents the `index` leaves out: a document that has any one of them is
	  not in it. Such a document is found by its name from its start (the primary key), never by the middle of a value.

	Nothing else matches the middle of a number or a field: no other index can serve that.
	`min_chars` is the fewest characters a search box waits for before it asks. `page_len` is the number of rows a
	caller gets when it asks for no number.
	"""

	doctype: str
	number: bool = True
	fields_prefix: tuple[str, ...] = ()
	words: bool = False
	linked: tuple[tuple[str, str], ...] = ()
	index: str | None = None
	index_fields: tuple[str, ...] = ()
	unindexed: tuple[tuple[str, object], ...] = ()
	min_chars: int = 1
	page_len: int = 20
