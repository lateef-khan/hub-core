# License: MIT

from typing import NamedTuple, Self

AUTH_SCHEME = "token "


class ApiPair(NamedTuple):
	"""A framework API key and its secret. The Hub calls the ERP with them."""

	key: str
	secret: str

	@classmethod
	def from_token_line(cls, line: str) -> Self | None:
		"""The pair of an `Authorization` value, `token <key>:<secret>`, or None when the line is not a whole pair."""
		if not line.startswith(AUTH_SCHEME):
			return None

		key, _, secret = line.removeprefix(AUTH_SCHEME).partition(":")
		return cls(key, secret) if key and secret else None
