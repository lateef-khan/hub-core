# License: MIT
"""The check on the sign-in note the Hub hands to ``/api/method/hub_sign_in.sign_in``.

The note is an HS256 JWT signed with the secret the Hub and this site share. It carries ``sub`` (the
Frappe user name), ``aud`` = ``"erp"``, ``exp`` (60 seconds after it was made) and ``jti`` (a random id).

Nothing here imports Frappe: the user lookup and the one-time store are passed in.
"""

import math
from collections.abc import Callable
from typing import Protocol

import jwt

AUDIENCE = "erp"

# Guest is an enabled user, so "is the user enabled" alone would sign anyone in as Guest.
# Administrator is never a Linked user: the back-door admin signs in on the site's own form.
RESERVED_USERS = frozenset({"Guest", "Administrator"})

MIN_SECRET_BYTES = 32
# The Hub makes notes that last 60 seconds. A longer one means a broken or hostile signer.
MAX_LIFETIME_SECONDS = 120
# How far this site's clock may run ahead of the Hub's before good notes die early.
CLOCK_LEEWAY_SECONDS = 5

_REQUIRED_CLAIMS = ["exp", "sub", "aud", "jti"]
_MAX_NOTE_LENGTH = 4096


class NoteRefused(Exception):
	"""The note does not sign anyone in. The reason is for the log, never for the browser."""


class JtiStore(Protocol):
	def claim(self, jti: str, ttl_seconds: int) -> bool:
		"""Remembers `jti` for `ttl_seconds`. False if it was already remembered."""
		...


def verify_note(
	note: object,
	secret: object,
	*,
	now: float,
	is_enabled: Callable[[str], bool],
	store: JtiStore,
) -> str:
	"""Returns the Frappe user the note signs in, or raises `NoteRefused`.

	`jti` is claimed last, so a note that fails any other check is not used up.
	"""
	if not isinstance(secret, str) or not secret:
		raise NoteRefused("hub_secret is not set on this site")
	if len(secret.encode()) < MIN_SECRET_BYTES:
		raise NoteRefused(f"hub_secret is shorter than {MIN_SECRET_BYTES} bytes")
	if not isinstance(note, str) or not note or len(note) > _MAX_NOTE_LENGTH:
		raise NoteRefused("no note")

	try:
		claims = jwt.decode(
			note,
			secret,
			algorithms=["HS256"],
			audience=AUDIENCE,
			options={"require": _REQUIRED_CLAIMS, "verify_exp": False, "strict_aud": True},
		)
	except jwt.PyJWTError as error:
		raise NoteRefused(f"note not valid: {type(error).__name__}") from error

	exp, sub, jti = claims["exp"], claims["sub"], claims["jti"]
	if isinstance(exp, bool) or not isinstance(exp, int | float):
		raise NoteRefused("exp is not a number")
	if not isinstance(sub, str) or not sub or not isinstance(jti, str) or not jti:
		raise NoteRefused("sub or jti is empty")
	if now >= exp + CLOCK_LEEWAY_SECONDS:
		raise NoteRefused("note expired")
	if exp - now > MAX_LIFETIME_SECONDS:
		raise NoteRefused("note lasts too long")
	if sub in RESERVED_USERS or not is_enabled(sub):
		raise NoteRefused("user is missing or disabled")
	if not store.claim(jti, max(1, math.ceil(exp + CLOCK_LEEWAY_SECONDS - now))):
		raise NoteRefused("note already used")

	return sub
