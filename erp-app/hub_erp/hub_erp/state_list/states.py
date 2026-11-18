# License: MIT
"""The rules that turn what was typed into the stored state code. No database here: the caller gives the country's rows of the
list (`lookup.py`), each `(ISO code, name)`, such as `("US-TX", "Texas")`.

The stored value is the part of the ISO 3166-2 code after the country and the dash (`US-TX` is saved as `TX`). The country
is the Address's own country, so the full code is always its ISO alpha-2 code, a dash, and the stored value.
"""

Row = tuple[str, str]


def prefix(country_code: str) -> str:
	"""`US-` for the code `us` or `US`: what every ISO 3166-2 code of that country starts with."""
	return f"{country_code.strip().upper()}-"


def stored_code(iso_code: str, country_code: str) -> str:
	"""`TX` for `US-TX`."""
	return iso_code[len(prefix(country_code)) :]


def options(rows: list[Row], country_code: str) -> list[dict]:
	"""The drop-down's entries, in name order: the name to show and the code to store."""
	entries = [{"value": stored_code(code, country_code), "label": name} for code, name in rows]

	return sorted(entries, key=lambda entry: entry["label"].casefold())


def resolve(typed: str, country_code: str, rows: list[Row]) -> str | None:
	"""The code to store for `typed`, or None when the country's list has no one row for it.

	`typed` may be the code (`TX`), the full ISO code (`US-TX`) or the name (`Texas`), in any case. A code wins over a name.
	A blank stays blank. A name that two rows share is refused: there is no telling which is meant.
	"""
	text = " ".join((typed or "").split())
	if not text:
		return ""

	wanted = text.casefold()
	bare = wanted.removeprefix(prefix(country_code).casefold())
	by_code = {
		stored_code(code, country_code).casefold(): stored_code(code, country_code) for code, _ in rows
	}
	if bare in by_code:
		return by_code[bare]

	named = {
		stored_code(code, country_code) for code, name in rows if " ".join(name.split()).casefold() == wanted
	}

	return named.pop() if len(named) == 1 else None
