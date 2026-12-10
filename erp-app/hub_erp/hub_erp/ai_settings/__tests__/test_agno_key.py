"""Agno's own key: Agno signs each read of the model servers with the seed site setup prints, and the ERP takes only a
note of that key, for the ERP, that has not run out (docs/erp-app/ai-settings.md)."""

import base64
import time
from unittest import mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_agents import run_note
from hub_erp.ai_settings import agno_key
from hub_erp.ai_settings.types.agno_note_error import AgnoNoteError


def site_keys() -> tuple[Ed25519PrivateKey, Ed25519PrivateKey]:
	with mock.patch.object(run_note, "get_encryption_key", return_value="site-key"):
		return agno_key.agno_key(), run_note.site_key()


def agnos_note(seed: str, **changes) -> str:
	"""A note as Agno makes it, from the seed of its ERP_SIGNING_KEY alone."""
	key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed))
	claims = {"sub": "agno", "aud": "hub-erp", "exp": int(time.time()) + 60, **changes}

	return jwt.encode(claims, key, algorithm="EdDSA")


def test_a_note_signed_with_the_seed_setup_prints_is_taken():
	key, _site = site_keys()

	agno_key.check_agno_note(key.public_key(), agnos_note(agno_key.seed_line(key)))


def test_agnos_key_is_not_the_run_note_key_so_agno_cannot_sign_a_run_note():
	key, site = site_keys()

	assert agno_key.seed_line(key) != agno_key.seed_line(site)
	with pytest.raises(AgnoNoteError):
		agno_key.check_agno_note(key.public_key(), agnos_note(agno_key.seed_line(site)))


@pytest.mark.parametrize(
	"changes",
	[
		{"exp": int(time.time()) - 1},
		{"aud": "hub-agno"},
		{"sub": "someone"},
	],
	ids=["ran out", "for Agno, not the ERP", "names another signer"],
)
def test_a_note_that_ran_out_or_is_for_another_reader_or_signer_is_refused(changes):
	key, _site = site_keys()

	with pytest.raises(AgnoNoteError):
		agno_key.check_agno_note(key.public_key(), agnos_note(agno_key.seed_line(key), **changes))
