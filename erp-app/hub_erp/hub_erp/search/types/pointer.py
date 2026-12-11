# License: MIT
"""A field that points at a document of the list's DocType, read from the field list of another DocType (`list_search.py`)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pointer:
	"""`field` of a `source` document points at the list's document: a Link field, or a Dynamic Link field whose `type_field`
	holds the list's DocType. With `child`, the field is on a row of the source's child table of that DocType."""

	source: str
	field: str
	type_field: str | None = None
	child: str | None = None
