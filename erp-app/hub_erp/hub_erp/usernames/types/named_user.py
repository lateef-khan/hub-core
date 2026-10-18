# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class NamedUser:
	"""One user, as `plan_usernames` reads them: the name's two parts, already cleaned to letters."""

	user: str
	first: str
	last: str
