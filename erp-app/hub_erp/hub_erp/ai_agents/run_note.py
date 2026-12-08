# License: MIT
"""The run note: which person an AI agent works for in one Ask AI run (docs/erp-app/ai-agent-rights/run-note.md).

It is a JWT with the claim names of OAuth token exchange (RFC 8693): `sub` is the person, `act.sub` the agent. Only the
ERP makes it: the Ask AI route signs one per request with an Ed25519 key derived from the site's own encryption key, so
there is no new secret. Agno holds only the public key (its `JWT_VERIFICATION_KEY`): it checks the note as the run's
sign-in, runs the chat as the person, and passes the note on, in the `X-Hub-Run-Note` header, with each of the agent's
MCP calls. There the ERP checks it again (`check_request`, an `auth_hooks` entry). The model never sees it.
"""

import hashlib
import hmac
import time

import frappe
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from frappe.utils.password import get_encryption_key

from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.types.run_note_error import RunNoteError

HEADER = "X-Hub-Run-Note"
# A run made for a person in a chat. `job` and `approved` are kept for runs that work alone and for an approved write.
PERSON = "person"
# Long enough for most runs; short enough that a copied note soon stops working. nginx's 120 seconds and the
# Ask AI route's ANSWER_SECONDS cut only a quiet answer, so a run can stream for longer. Its ERP calls after
# this lifetime get 401: the run can read nothing more, which fails closed and shows no data.
LIFETIME_SECONDS = 300
ALGORITHM = "EdDSA"
# The AgentOS's id (agno-image/app/company_agents.py): Agno refuses a note made for another AgentOS.
AUDIENCE = "hub-agno"
# Agno's scope for a run through its AG-UI route. Agno has no narrower scope there: the note names its one agent, and
# the ERP refuses it on the calls of any other agent.
SCOPES = ["agents:run"]
REQUEST_KEY = "hub_erp_run_note"
# The note's key is the site's encryption key run through HMAC with this label, so it opens nothing else.
KEY_LABEL = b"hub_erp.ai_agents.run_note"


def site_key() -> Ed25519PrivateKey:
	seed = hmac.new(get_encryption_key().encode(), KEY_LABEL, hashlib.sha256).digest()

	return Ed25519PrivateKey.from_private_bytes(seed)


def public_key_line(key: Ed25519PrivateKey) -> str:
	"""Return the public key as one OpenSSH line, the form Agno's `JWT_VERIFICATION_KEY` takes in an env file."""
	return (
		key.public_key()
		.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
		.decode()
	)


def make_note(key: Ed25519PrivateKey, *, person: str, agent: str, thread: str, now: float) -> str:
	"""Return a person note: `agent` works for `person` in the chat thread `thread`."""
	claims = {
		"sub": person,
		"act": {"sub": agent},
		"kind": PERSON,
		"thread": thread,
		"aud": AUDIENCE,
		"scopes": SCOPES,
		"exp": int(now) + LIFETIME_SECONDS,
	}

	return jwt.encode(claims, key, algorithm=ALGORITHM)


def read_note(key: Ed25519PublicKey, note: str, agent: str) -> str:
	"""Return the person of a good person note for `agent`. Raise RunNoteError for any other note."""
	try:
		claims = jwt.decode(
			note,
			key,
			algorithms=[ALGORITHM],
			audience=AUDIENCE,
			options={"require": ["exp", "sub", "act", "kind", "aud"]},
		)
	except jwt.InvalidTokenError as error:
		raise RunNoteError(f"The run note is not valid: {type(error).__name__}.") from None

	actor = claims["act"]

	if not isinstance(actor, dict) or actor.get("sub") != agent:
		raise RunNoteError(f"The run note is for another agent than {agent}.")

	if claims["kind"] != PERSON:
		raise RunNoteError(f"A run note of kind {claims['kind']!r} is not made for a chat.")

	if not isinstance(claims["sub"], str) or not claims["sub"]:
		raise RunNoteError("The run note names no person.")

	return claims["sub"]


def make_person_note(person: str, agent: str, thread: str) -> str:
	return make_note(site_key(), person=person, agent=agent, thread=thread, now=time.time())


def check_request() -> None:
	"""`auth_hooks`: keep the person of an agent user's run note for this request, or refuse the request.

	It runs right after the key signs in, when the agent user is known; `before_request` runs before that. A request
	with no note acts with the agent's own rights, as before.
	"""
	user = frappe.session.user
	agent = agent_of(user)
	note = frappe.get_request_header(HEADER)

	if not agent or not note:
		return

	try:
		person = read_note(site_key().public_key(), note, agent)
	except RunNoteError as error:
		raise frappe.AuthenticationError(str(error)) from None

	setattr(frappe.local, REQUEST_KEY, (user, person))


def run_person(user: str) -> str | None:
	"""Return the person the agent user `user` works for in this request, or None when it works alone."""
	checked = getattr(frappe.local, REQUEST_KEY, None)

	return checked[1] if checked and checked[0] == user else None
