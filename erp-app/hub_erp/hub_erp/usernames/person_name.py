# License: MIT
"""Splits a person's full name into the ERP's first_name and last_name.

The last word is the last name; everything before it is the first name. A single word is a first name
only. `apply.split_existing_names` splits the users whose first_name holds the whole name this way, and a
company's own import of people can use it too.
"""


def split_full_name(full_name: str | None) -> tuple[str, str]:
	"""("Alan Rice") -> ("Alan", "Rice"); ("Mary Ann Smith") -> ("Mary Ann", "Smith"); ("Ana") -> ("Ana", "")."""
	words = (full_name or "").split()
	if len(words) < 2:
		return (words[0] if words else ""), ""
	return " ".join(words[:-1]), words[-1]
