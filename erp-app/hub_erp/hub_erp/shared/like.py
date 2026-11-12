# License: MIT
"""The text of a `like` filter, with what a person typed escaped, so it is matched as typed.

In a `like` pattern `%` is any text and `_` is any one character, and a backslash makes the character after it plain. A person
who types `50%` or `A_1` means those characters. Unescaped, `%` at the start of a pattern also reads the whole table. Each
character is escaped with a backslash, the default escape of MariaDB and PostgreSQL. The value goes to the database as a
parameter (`frappe.get_list`, `frappe.db.sql` with `%s`, the query builder), so the backslash reaches the `like` as written.
"""


def escape_like(text: str) -> str:
	"""`text` with its backslashes, `%` and `_` made plain."""
	return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def like_prefix(text: str) -> str:
	"""The pattern of the values that start with `text`. An index on the column serves it."""
	return f"{escape_like(text)}%"


def like_contains(text: str) -> str:
	"""The pattern of the values that have `text` anywhere. No index serves it: the database reads every row."""
	return f"%{escape_like(text)}%"
