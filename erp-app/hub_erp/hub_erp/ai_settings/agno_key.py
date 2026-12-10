# License: MIT
"""Agno's own key, with which it signs each read of the model servers (docs/erp-app/ai-settings.md).

Like the run note's key, it is derived from the site's encryption key, so the site stores no new secret. Site setup
prints its seed once per run for `AGNO_ERP_SIGNING_KEY`; the ERP checks Agno's short note with its public half.
"""

import base64

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from hub_erp.ai_agents.run_note import ALGORITHM, derived_key
from hub_erp.ai_settings.types.agno_note_error import AgnoNoteError

HEADER = "X-Hub-Agno-Note"
AUDIENCE = "hub-erp"
SUBJECT = "agno"
KEY_LABEL = b"hub_erp.ai_settings.agno_key"


def agno_key() -> Ed25519PrivateKey:
	return derived_key(KEY_LABEL)


def seed_line(key: Ed25519PrivateKey) -> str:
	"""Return the key's 32-byte seed in base64, one line, the form Agno's `ERP_SIGNING_KEY` takes in an env file."""
	seed = key.private_bytes(
		serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
	)

	return base64.b64encode(seed).decode()


def check_agno_note(key: Ed25519PublicKey, note: str) -> None:
	"""Raise AgnoNoteError unless `note` is a note Agno signed with its key, for the ERP, that has not run out."""
	try:
		claims = jwt.decode(
			note,
			key,
			algorithms=[ALGORITHM],
			audience=AUDIENCE,
			options={"require": ["exp", "sub", "aud"]},
		)
	except jwt.InvalidTokenError as error:
		raise AgnoNoteError(f"Agno's note is not valid: {type(error).__name__}.") from None

	if claims["sub"] != SUBJECT:
		raise AgnoNoteError(f"Agno's note names {claims['sub']!r}, not {SUBJECT!r}.")
