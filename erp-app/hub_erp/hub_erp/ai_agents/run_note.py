"""The run note: who an AI agent works for in one Agno run, a person, a background job or a Hub program
(docs/erp-app/ai-agent-rights/run-note.md).

It is a JWT with the claim names of OAuth token exchange (RFC 8693): `sub` is the person, `job:<job method>` or the
program's visitor or caller, `act.sub` the agent. The ERP makes the person and job notes, with an Ed25519 key derived
from the site's own encryption key, so there is no new secret: the Ask AI route signs a person note per run, and an
agent run (`ai_agents/runs.py`) a job note per run. The Hub program (the chat and the phone) signs its own `program`
notes with its own key, whose public half site setup writes to the site config. Agno holds only public keys (its
`JWT_VERIFICATION_KEY` and `PROGRAM_JWT_VERIFICATION_KEY`): it checks the note as the run's sign-in, and passes it on,
in the `X-Hub-Run-Note` header, with each of the agent's MCP calls. There the ERP checks it again (`check_request`, an
`auth_hooks` entry). The model never sees it.
"""

import hashlib
import hmac
import time

import frappe
import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from frappe.utils.password import get_encryption_key

from hub_erp.ai_agents.identity import agent_of
from hub_erp.ai_agents.types.run_note_error import RunNoteError

HEADER = "X-Hub-Run-Note"
PERSON = "person"
JOB = "job"
PROGRAM = "program"
PROGRAM_KEY = "hub_agno_program_key"
JOB_SUBJECT = "job:"
LIFETIME_SECONDS = 300
ALGORITHM = "EdDSA"
AUDIENCE = "hub-agno"
SCOPES = ["agents:run"]
REQUEST_KEY = "hub_erp_run_note"
SCHEDULED_JOB = "frappe.core.doctype.scheduled_job_type.scheduled_job_type.run_scheduled_job"
KEY_LABEL = b"hub_erp.ai_agents.run_note"


def derived_key(label: bytes) -> Ed25519PrivateKey:
	"""Return the Ed25519 key of `label`, derived from the site's encryption key, so no key is stored anywhere."""
	seed = hmac.new(get_encryption_key().encode(), label, hashlib.sha256).digest()

	return Ed25519PrivateKey.from_private_bytes(seed)


def site_key() -> Ed25519PrivateKey:
	return derived_key(KEY_LABEL)


def public_key_line(key: Ed25519PrivateKey) -> str:
	"""Return the public key as one OpenSSH line, the form Agno's `JWT_VERIFICATION_KEY` takes in an env file."""
	return (
		key.public_key()
		.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
		.decode()
	)


def make_note(
	key: Ed25519PrivateKey,
	*,
	person: str,
	agent: str,
	thread: str | None,
	now: float,
	scopes: list[str] = SCOPES,
	run: str | None = None,
) -> str:
	"""Return a person note: `agent` works for `person`, in the chat thread `thread` and the run `run` when the note
	runs a chat, with Agno's `scopes`."""
	claims = {
		"sub": person,
		"act": {"sub": agent},
		"kind": PERSON,
		"aud": AUDIENCE,
		"scopes": scopes,
		"iat": int(now),
		"exp": int(now) + LIFETIME_SECONDS,
	}

	if thread:
		claims["thread"] = thread

	if run:
		claims["run"] = run

	return jwt.encode(claims, key, algorithm=ALGORITHM)


def make_job_note(
	key: Ed25519PrivateKey, *, job: str, agent: str, scopes: list[str], seconds: int, now: float
) -> str:
	"""Return a job note: `agent` works for the background job whose method is `job`, with Agno's `scopes`, for
	`seconds`."""
	claims = {
		"sub": f"{JOB_SUBJECT}{job}",
		"act": {"sub": agent},
		"kind": JOB,
		"aud": AUDIENCE,
		"scopes": scopes,
		"exp": int(now) + seconds,
	}

	return jwt.encode(claims, key, algorithm=ALGORITHM)


def read_note(
	key: Ed25519PublicKey, note: str, agent: str, program_key: Ed25519PublicKey | None = None
) -> str | None:
	"""Return the person of a good person note for `agent`, or None for a good job or program note: a job's run and a
	Hub program's run have the agent's own rights. The site's key `key` signs the person and job notes, and the Hub
	program's key `program_key` only program notes. Raise RunNoteError for any other note."""
	claims, by_program = verified_claims(note, key, program_key)
	actor = claims["act"]

	if not isinstance(actor, dict) or actor.get("sub") != agent:
		raise RunNoteError(f"The run note is for another agent than {agent}.")

	subject = claims["sub"]

	if not isinstance(subject, str) or not subject:
		raise RunNoteError("The run note names no one.")

	if by_program:
		if claims["kind"] == PROGRAM:
			return None

		raise RunNoteError("The Hub program's key signs only a program's run note.")

	if claims["kind"] == PERSON:
		return subject

	if claims["kind"] == JOB and subject.startswith(JOB_SUBJECT) and subject != JOB_SUBJECT:
		return None

	raise RunNoteError(
		f"A run note of kind {claims['kind']!r} that names {subject!r} is not one the ERP makes."
	)


def verified_claims(
	note: str, key: Ed25519PublicKey, program_key: Ed25519PublicKey | None
) -> tuple[dict, bool]:
	"""Return the claims of `note`, and whether the Hub program's key signed it. The site's key is tried first, and the
	program's only when the site's signature does not match. Raise RunNoteError when neither checks out."""
	try:
		return checked_claims(note, key), False
	except jwt.InvalidSignatureError:
		if program_key is None:
			raise RunNoteError("The run note is not valid: InvalidSignatureError.") from None
	except jwt.InvalidTokenError as error:
		raise RunNoteError(f"The run note is not valid: {type(error).__name__}.") from None

	try:
		return checked_claims(note, program_key), True
	except jwt.InvalidTokenError as error:
		raise RunNoteError(f"The run note is not valid: {type(error).__name__}.") from None


def checked_claims(note: str, key: Ed25519PublicKey) -> dict:
	return jwt.decode(
		note,
		key,
		algorithms=[ALGORITHM],
		audience=AUDIENCE,
		options={"require": ["exp", "sub", "act", "kind", "aud"]},
	)


def program_key() -> Ed25519PublicKey | None:
	"""Return the Hub program's public key, which site setup writes from AGNO_PROGRAM_JWT_VERIFICATION_KEY, or None."""
	line = (frappe.conf.get(PROGRAM_KEY) or "").strip()

	if not line:
		return None

	try:
		key = serialization.load_ssh_public_key(line.encode())
	except ValueError, UnsupportedAlgorithm:
		key = None

	if not isinstance(key, Ed25519PublicKey):
		raise RunNoteError(f"{PROGRAM_KEY} in the site config is not an OpenSSH Ed25519 public key line.")

	return key


def make_person_note(
	person: str, agent: str, thread: str | None, scopes: list[str] = SCOPES, run: str | None = None
) -> str:
	return make_note(
		site_key(), person=person, agent=agent, thread=thread, now=time.time(), scopes=scopes, run=run
	)


def make_running_job_note(agent: str, scopes: list[str], seconds: int) -> str:
	"""Return a job note for the background job that runs now. Only a job the queue worker runs has `frappe.local.job`,
	so a web request cannot make one."""
	job = running_job()

	if not job:
		raise RunNoteError("A job note is made only inside a background job.")

	return make_job_note(site_key(), job=job, agent=agent, scopes=scopes, seconds=seconds, now=time.time())


def running_job() -> str | None:
	"""Return the method of the background job that runs now, or None outside a job. The scheduler runs each of its
	jobs through one wrapper of the framework, so a scheduled job is named by its Scheduled Job Type's method."""
	job = getattr(frappe.local, "job", None)

	if not job:
		return None

	if job.method == SCHEDULED_JOB:
		return frappe.db.get_value("Scheduled Job Type", job.kwargs["scheduled_job_type"], "method")

	return job.method


def check_request() -> None:
	"""`auth_hooks`: keep the person of an agent user's run note for this request, or refuse the request.

	It runs right after the key signs in, when the agent user is known; `before_request` runs before that. A request
	with no note, or with a job or program note, acts with the agent's own rights.
	"""
	user = frappe.session.user
	agent = agent_of(user)
	note = frappe.get_request_header(HEADER)

	if not agent or not note:
		return

	try:
		person = read_note(site_key().public_key(), note, agent, program_key())
	except RunNoteError as error:
		raise frappe.AuthenticationError(str(error)) from None

	if person:
		setattr(frappe.local, REQUEST_KEY, (user, person))


def run_person(user: str) -> str | None:
	"""Return the person the agent user `user` works for in this request, or None when it works alone."""
	checked = getattr(frappe.local, REQUEST_KEY, None)

	return checked[1] if checked and checked[0] == user else None
