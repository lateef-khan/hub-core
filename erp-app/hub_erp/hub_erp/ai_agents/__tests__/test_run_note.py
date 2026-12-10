"""The run note of an Ask AI run: the ERP signs it for a person and one agent, Agno can check it with the public key
alone, and the ERP refuses one that was changed, ran out, or names another agent. A Hub program's note is checked with
the program's own key and gives the agent its own rights (docs/erp-app/ai-agent-rights/run-note.md)."""

import base64
import hashlib
import hmac
import time
from types import SimpleNamespace
from unittest import mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_agents import run_note
from hub_erp.ai_agents.types.run_note_error import RunNoteError

KEY = Ed25519PrivateKey.from_private_bytes(b"k" * 32)
OTHER_KEY = Ed25519PrivateKey.from_private_bytes(b"x" * 32)
PROGRAM_KEY = Ed25519PrivateKey.from_private_bytes(b"p" * 32)
PERSON = "alice@example.com"
AGENT = "helper"
AGENT_USER = "hub-ai-helper@erp.invalid"


def base64url(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def a_note(**changes) -> str:
	made = {"key": KEY, "person": PERSON, "agent": AGENT, "thread": "t-1", "now": time.time()}
	made.update(changes)
	return run_note.make_note(made.pop("key"), **made)


def test_a_note_names_the_person_as_sub_and_the_agent_as_act_as_rfc_8693_does():
	claims = jwt.decode(a_note(), options={"verify_signature": False})

	assert {name: claims[name] for name in ("sub", "act", "kind", "thread")} == {
		"sub": PERSON,
		"act": {"sub": AGENT},
		"kind": "person",
		"thread": "t-1",
	}


def test_agno_checks_a_note_with_the_public_key_line_and_finds_its_audience_and_run_scope():
	claims = jwt.decode(a_note(), run_note.public_key_line(KEY), algorithms=["EdDSA"], audience="hub-agno")

	assert (claims["sub"], claims["scopes"]) == (PERSON, ["agents:run"])


def test_a_note_ends_a_few_minutes_after_it_is_made():
	claims = jwt.decode(a_note(now=1_000_000), options={"verify_signature": False, "verify_exp": False})

	assert claims["exp"] == 1_000_000 + 300


def test_a_note_for_one_chat_run_names_that_run_and_when_it_was_made():
	claims = jwt.decode(
		a_note(run="run-1", now=1_000_000), options={"verify_signature": False, "verify_exp": False}
	)

	assert (claims["run"], claims["iat"]) == ("run-1", 1_000_000)


def test_a_good_note_gives_back_its_person():
	assert run_note.read_note(KEY.public_key(), a_note(), AGENT) == PERSON


@pytest.mark.parametrize(
	"note",
	[
		pytest.param(a_note(key=OTHER_KEY), id="signed with another key"),
		pytest.param(a_note(now=time.time() - 3600), id="ran out"),
		pytest.param(a_note(agent="mail-drafter"), id="for another agent"),
		pytest.param("not-a-note", id="not a token"),
	],
)
def test_a_bad_note_is_refused(note):
	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), note, AGENT)


def test_a_note_whose_person_was_changed_is_refused():
	head, _claims, signature = a_note().split(".")
	forged = jwt.encode(
		{
			"sub": "mallory@example.com",
			"act": {"sub": AGENT},
			"kind": "person",
			"aud": "hub-agno",
			"exp": time.time() + 300,
		},
		OTHER_KEY,
		algorithm="EdDSA",
	).split(".")[1]

	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), f"{head}.{forged}.{signature}", AGENT)


def test_a_note_signed_with_the_public_key_as_a_shared_secret_is_refused():
	head = base64url(b'{"alg":"HS256","typ":"JWT"}')
	body = base64url(
		b'{"sub":"mallory@example.com","act":{"sub":"helper"},"kind":"person","aud":"hub-agno","exp":9999999999}'
	)
	public = run_note.public_key_line(KEY).encode()
	signature = base64url(hmac.new(public, f"{head}.{body}".encode(), hashlib.sha256).digest())
	forged = f"{head}.{body}.{signature}"

	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), forged, AGENT)


def a_job_note(**changes) -> str:
	made = {
		"key": KEY,
		"job": "acme.jobs.mail.run",
		"agent": AGENT,
		"scopes": ["workflows:mail-drafter:run"],
		"seconds": 360,
		"now": time.time(),
	}
	made.update(changes)
	return run_note.make_job_note(made.pop("key"), **made)


def test_a_job_note_names_the_job_as_sub_and_the_agent_as_act():
	claims = jwt.decode(a_job_note(now=1_000_000), options={"verify_signature": False, "verify_exp": False})

	assert {name: claims[name] for name in ("sub", "act", "kind", "aud", "scopes", "exp")} == {
		"sub": "job:acme.jobs.mail.run",
		"act": {"sub": AGENT},
		"kind": "job",
		"aud": "hub-agno",
		"scopes": ["workflows:mail-drafter:run"],
		"exp": 1_000_360,
	}


def test_a_good_job_note_gives_back_no_person_so_the_agent_keeps_its_own_rights():
	assert run_note.read_note(KEY.public_key(), a_job_note(), AGENT) is None


def test_a_job_note_for_another_agent_is_refused():
	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), a_job_note(agent="mail-drafter"), AGENT)


@pytest.mark.parametrize(
	("kind", "sub"),
	[
		pytest.param("job", PERSON, id="a job note that names a person"),
		pytest.param("approval", PERSON, id="a kind the ERP does not make"),
	],
)
def test_a_note_of_an_unknown_shape_is_refused(kind, sub):
	note = jwt.encode(
		{"sub": sub, "act": {"sub": AGENT}, "kind": kind, "aud": "hub-agno", "exp": time.time() + 300},
		KEY,
		algorithm="EdDSA",
	)

	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), note, AGENT)


def test_a_job_note_is_made_only_inside_a_background_job(monkeypatch):
	frappe = mock.MagicMock()
	frappe.local = SimpleNamespace()
	monkeypatch.setattr(run_note, "frappe", frappe)
	monkeypatch.setattr(run_note, "site_key", lambda: KEY)

	with pytest.raises(RunNoteError):
		run_note.make_running_job_note(AGENT, ["agents:helper:run"], 300)

	frappe.local.job = SimpleNamespace(method="acme.jobs.mail.run")
	claims = jwt.decode(
		run_note.make_running_job_note(AGENT, ["agents:helper:run"], 300), options={"verify_signature": False}
	)

	assert claims["sub"] == "job:acme.jobs.mail.run"


class Request:
	"""The request as the auth hook reads it: the signed-in user and one header."""

	def __init__(self, monkeypatch, user: str, note: str | None, program_key: str | None = None):
		self.local = SimpleNamespace()
		frappe = mock.MagicMock()
		monkeypatch.setattr(run_note, "frappe", frappe)
		frappe.conf = {run_note.PROGRAM_KEY: program_key} if program_key else {}
		frappe.session = SimpleNamespace(user=user)
		frappe.local = self.local
		frappe.get_request_header = lambda name, default=None: note if name == run_note.HEADER else default
		frappe.AuthenticationError = type("AuthenticationError", (Exception,), {})
		monkeypatch.setattr(run_note, "site_key", lambda: KEY)


def test_an_agent_that_sends_a_good_note_works_for_its_person(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_note())

	run_note.check_request()

	assert run_note.run_person(AGENT_USER) == PERSON


def test_an_agent_that_sends_a_bad_note_is_refused_and_works_for_no_one(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_note(agent="mail-drafter"))

	with pytest.raises(run_note.frappe.AuthenticationError):
		run_note.check_request()

	assert run_note.run_person(AGENT_USER) is None


def test_an_agent_that_sends_a_good_job_note_works_alone(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_job_note())

	run_note.check_request()

	assert run_note.run_person(AGENT_USER) is None


def test_an_agent_that_sends_no_note_works_alone_as_before(monkeypatch):
	Request(monkeypatch, AGENT_USER, None)

	run_note.check_request()

	assert run_note.run_person(AGENT_USER) is None


def test_a_person_who_sends_a_note_is_not_touched(monkeypatch):
	Request(monkeypatch, PERSON, "not-a-note")

	run_note.check_request()

	assert run_note.run_person(PERSON) is None


def test_the_person_counts_only_for_the_agent_user_the_note_was_checked_for(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_note())

	run_note.check_request()

	assert run_note.run_person("hub-ai-mail-drafter@erp.invalid") is None


def test_a_note_made_on_one_site_is_refused_on_a_site_with_another_encryption_key():
	with mock.patch.object(run_note, "get_encryption_key", return_value="site-a-key"):
		note = a_note(key=run_note.site_key())

	with (
		mock.patch.object(run_note, "get_encryption_key", return_value="site-b-key"),
		pytest.raises(RunNoteError),
	):
		run_note.read_note(run_note.site_key().public_key(), note, AGENT)


def a_program_note(key: Ed25519PrivateKey = PROGRAM_KEY, **changes) -> str:
	"""A note as the Hub program's `agno` crate signs it (docs/rust/agno.md): the visitor as `sub`, the agent as `act`."""
	claims = {
		"sub": "chatwoot:12",
		"act": {"sub": AGENT},
		"kind": "program",
		"aud": "hub-agno",
		"scopes": [f"agents:{AGENT}:run"],
		"exp": int(time.time()) + 180,
	}
	claims.update(changes)
	return jwt.encode(claims, key, algorithm="EdDSA")


def test_a_good_program_note_gives_back_no_person_so_the_agent_keeps_its_own_rights():
	assert run_note.read_note(KEY.public_key(), a_program_note(), AGENT, PROGRAM_KEY.public_key()) is None


@pytest.mark.parametrize(
	("note", "program_key"),
	[
		pytest.param(a_program_note(), None, id="the site has no program key"),
		pytest.param(a_program_note(key=KEY), PROGRAM_KEY.public_key(), id="signed with the site's key"),
		pytest.param(
			a_program_note(act={"sub": "mail-drafter"}), PROGRAM_KEY.public_key(), id="for another agent"
		),
		pytest.param(a_program_note(exp=int(time.time()) - 60), PROGRAM_KEY.public_key(), id="ran out"),
	],
)
def test_a_bad_program_note_is_refused(note, program_key):
	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), note, AGENT, program_key)


def test_the_programs_key_cannot_sign_a_person_note():
	note = a_note(key=PROGRAM_KEY)

	with pytest.raises(RunNoteError):
		run_note.read_note(KEY.public_key(), note, AGENT, PROGRAM_KEY.public_key())


def test_an_agent_that_sends_a_program_note_works_alone_with_the_key_site_setup_wrote(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_program_note(), program_key=run_note.public_key_line(PROGRAM_KEY))

	run_note.check_request()

	assert run_note.run_person(AGENT_USER) is None


def test_a_program_note_on_a_site_without_the_programs_key_is_refused(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_program_note())

	with pytest.raises(run_note.frappe.AuthenticationError):
		run_note.check_request()


def test_a_program_key_that_is_not_a_key_line_refuses_the_note(monkeypatch):
	Request(monkeypatch, AGENT_USER, a_program_note(), program_key="not a key")

	with pytest.raises(run_note.frappe.AuthenticationError):
		run_note.check_request()
