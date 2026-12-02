# License: MIT
"""The username rule: a user's first name, in lower case, letters only (`alan`, not the framework's `alan_rice`).

When two or more users share that first name, each gets the first name plus the first letter of the
last name (`timw`, `timt`). If that still clashes, the next letters of the last name follow (`timwr`),
then a number (`timwright2`). A user added later whose first name is taken gets the first name plus the
last initial, and the user who holds the first name keeps it.

This file only decides names; `apply.py` reads and writes the users.
"""

import itertools
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Iterator

from hub_erp.usernames.types.named_user import NamedUser


def letters_only(text: str | None) -> str:
	"""Lower case, a to z only. An accent goes with its letter ("José" -> "jose")."""
	ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
	return re.sub(r"[^a-z]", "", ascii_text.lower())


def name_parts(first_name: str | None, last_name: str | None) -> tuple[str, str]:
	"""(first, last) as letters only. Only the first word of first_name counts as the first name.
	A user whose last_name is empty and whose first_name holds several words (not split yet) has the
	last word as the last name."""
	words = (first_name or "").split()
	last = (last_name or "").strip()
	if not last and len(words) > 1:
		last = words[-1]
	return letters_only(words[0] if words else ""), letters_only(last)


def candidates(first: str, last: str, *, shared: bool = False) -> Iterator[str]:
	"""The usernames to try, best first. Never ends.

	`shared`: other users have this first name too, so the plain first name is not offered to a user
	who has a last name."""
	if not shared or not last:
		yield first
	for length in range(1, len(last) + 1):
		yield first + last[:length]
	for number in itertools.count(2):
		yield f"{first}{last}{number}"


def first_free(names: Iterable[str], taken: set[str]) -> str:
	return next(name for name in names if name not in taken)


def username_for_new_user(first: str, last: str, taken: Iterable[str]) -> str:
	"""A user added later: the plain first name if it is free, else first name + last initial, and on."""
	return first_free(candidates(first, last), {name.lower() for name in taken})


def plan_usernames(users: list[NamedUser], reserved: Iterable[str] = ()) -> dict[str, str]:
	"""The username of each user in `users`, as {user: username}. `reserved` are usernames that belong
	to users outside the list. A user with no first name gets none.

	A first name held by one user is that user's username. A first name shared by several is not given
	to any of them with a last name: each gets first name + last initial, and so on (see the top of the
	file). Where two users clash on every try, the one earlier in the list gets the shorter name; pass them oldest first."""
	taken = {name.lower() for name in reserved}
	by_first = defaultdict(list)
	for user in users:
		if user.first:
			by_first[user.first].append(user)

	plan = {}
	# Single first names first, so a shared name's `timw` cannot take a person's own `timw`.
	for first, group in by_first.items():
		if len(group) == 1:
			plan[group[0].user] = first_free(candidates(first, group[0].last), taken)
			taken.add(plan[group[0].user])
	for first, group in by_first.items():
		if len(group) > 1:
			for user in group:
				plan[user.user] = first_free(candidates(first, user.last, shared=True), taken)
				taken.add(plan[user.user])
	return plan
