# License: MIT
"""The note check, as the Hub's C# side makes notes (HS256, sub, aud = the app id, exp +60 s, jti).

The cases come from the sign-in contract in the plan, not from this code: a good note signs in; a
`aud` that is not a key of the site's `hub_apps`, a bad signature, an expired note, a used `jti` and a disabled user do not.
"""

import base64
import hashlib
import hmac
import json

import pytest

from hub_sign_in.note_sign_in.note import unverified_app, verify_note
from hub_sign_in.note_sign_in.types.note_refused import NoteRefused
from hub_sign_in.note_sign_in.types.sign_in import SignIn

SECRET = "a-shared-secret-of-at-least-32-bytes!!"
NOW = 1_800_000_000
APPS = {"erp": "/desk", "crm": "/crm"}


def b64(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_note(secret=SECRET, header=None, **overrides) -> str:
	"""Signs the way the Hub does: exact header and payload octets, HMAC-SHA256, base64url."""
	payload = {"sub": "ann@example.com", "aud": "erp", "exp": NOW + 60, "jti": "0123456789abcdef"}
	payload.update(overrides)
	payload = {key: value for key, value in payload.items() if value is not None}
	header = header or {"alg": "HS256", "typ": "JWT"}
	signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(payload).encode())}"
	signature = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
	return f"{signing_input}.{b64(signature)}"


class MemoryStore:
	def __init__(self):
		self.claimed = {}

	def claim(self, jti, ttl_seconds):
		if jti in self.claimed:
			return False
		self.claimed[jti] = ttl_seconds
		return True


def verify(note, *, secret=SECRET, now=NOW, enabled=("ann@example.com",), store=None, apps=APPS):
	return verify_note(
		note,
		secret,
		apps=apps,
		now=now,
		is_enabled=lambda user: user in enabled,
		store=store if store is not None else MemoryStore(),
	)


def test_a_good_note_names_its_user_and_its_app():
	assert verify(make_note()) == SignIn("ann@example.com", "erp")


def test_a_note_for_the_crm_names_the_crm():
	assert verify(make_note(aud="crm")) == SignIn("ann@example.com", "crm")


def test_the_jti_is_kept_until_the_note_and_its_leeway_are_over():
	store = MemoryStore()

	verify(make_note(), store=store)

	assert store.claimed == {"0123456789abcdef": 65}


def test_a_used_note_is_refused():
	store = MemoryStore()
	note = make_note()
	verify(note, store=store)

	with pytest.raises(NoteRefused, match="already used"):
		verify(note, store=store)


def test_a_note_is_expired_once_the_leeway_after_its_exp_is_over():
	with pytest.raises(NoteRefused, match="expired"):
		verify(make_note(), now=NOW + 65)


def test_a_note_within_five_seconds_after_exp_still_signs_in():
	assert verify(make_note(), now=NOW + 64).user == "ann@example.com"


def test_a_note_lasting_120_seconds_signs_in():
	assert verify(make_note(exp=NOW + 120)).user == "ann@example.com"


def test_a_note_lasting_more_than_120_seconds_is_refused():
	with pytest.raises(NoteRefused, match="too long"):
		verify(make_note(exp=NOW + 121))


def test_an_audience_list_is_refused_even_if_it_names_listed_apps():
	with pytest.raises(NoteRefused):
		verify(make_note(aud=["erp", "crm"]))


@pytest.mark.parametrize("aud", ["helpdesk", "ERP", "erp ", ""])
def test_an_audience_the_site_does_not_list_is_refused(aud):
	with pytest.raises(NoteRefused, match="aud"):
		verify(make_note(aud=aud))


def test_a_site_that_lists_only_the_erp_refuses_a_crm_note():
	with pytest.raises(NoteRefused, match="aud"):
		verify(make_note(aud="crm"), apps={"erp": "/desk"})


def test_a_site_with_no_apps_refuses_every_note():
	with pytest.raises(NoteRefused):
		verify(make_note(), apps={})


def test_a_refused_audience_does_not_use_the_note_up():
	store = MemoryStore()

	with pytest.raises(NoteRefused):
		verify(make_note(aud="helpdesk"), store=store)

	assert store.claimed == {}


def test_a_note_without_an_audience_is_refused():
	with pytest.raises(NoteRefused):
		verify(make_note(aud=None))


def test_a_note_signed_with_another_secret_is_refused():
	with pytest.raises(NoteRefused):
		verify(make_note(secret="another-secret-of-at-least-32-bytes!!"))


def test_an_unsigned_note_is_refused():
	payload = {"sub": "ann@example.com", "aud": "erp", "exp": NOW + 60, "jti": "x"}
	unsigned = f"{b64(json.dumps({'alg': 'none'}).encode())}.{b64(json.dumps(payload).encode())}."

	with pytest.raises(NoteRefused):
		verify(unsigned)


def test_a_note_with_another_algorithm_is_refused():
	with pytest.raises(NoteRefused):
		verify(make_note(header={"alg": "HS384", "typ": "JWT"}))


@pytest.mark.parametrize("claim", ["sub", "exp", "jti"])
def test_a_note_missing_a_claim_is_refused(claim):
	with pytest.raises(NoteRefused):
		verify(make_note(**{claim: None}))


def test_a_disabled_user_is_refused_and_the_note_is_not_used_up():
	store = MemoryStore()

	with pytest.raises(NoteRefused, match="missing or disabled"):
		verify(make_note(), enabled=(), store=store)

	assert store.claimed == {}


@pytest.mark.parametrize("user", ["Guest", "Administrator"])
def test_a_reserved_user_is_refused_even_though_it_is_enabled(user):
	with pytest.raises(NoteRefused):
		verify(make_note(sub=user), enabled=(user,))


@pytest.mark.parametrize("secret", [None, ""])
def test_a_site_without_a_secret_refuses_every_note(secret):
	with pytest.raises(NoteRefused, match="hub_secret"):
		verify(make_note(), secret=secret)


def test_a_secret_shorter_than_32_bytes_is_refused():
	short = "x" * 31

	with pytest.raises(NoteRefused, match="shorter"):
		verify(make_note(secret=short), secret=short)


def test_a_secret_of_32_bytes_is_enough():
	secret = "x" * 32

	assert verify(make_note(secret=secret), secret=secret).user == "ann@example.com"


@pytest.mark.parametrize("note", [None, "", "not-a-jwt", "a.b.c"])
def test_something_that_is_not_a_note_is_refused(note):
	with pytest.raises(NoteRefused):
		verify(note)


def test_a_refused_note_still_says_which_listed_app_it_was_for():
	expired = make_note(aud="crm", exp=NOW - 600)

	assert unverified_app(expired, APPS) == "crm"


@pytest.mark.parametrize(
	"note", [make_note(aud="helpdesk"), make_note(aud=["crm"]), make_note(aud=None), "not-a-jwt", "", None]
)
def test_a_note_for_no_listed_app_names_none(note):
	assert unverified_app(note, APPS) is None
