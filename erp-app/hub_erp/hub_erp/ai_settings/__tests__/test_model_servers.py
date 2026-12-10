"""The model servers as Agno reads them: only a call that Agno's key signed gets them, in the table's order with each
key, and the effort of each Agno agent that has one (docs/erp-app/ai-settings.md)."""

import time
from types import SimpleNamespace
from unittest import mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hub_erp.ai_settings import model_servers

AGNO_KEY = Ed25519PrivateKey.from_private_bytes(b"a" * 32)
OTHER_KEY = Ed25519PrivateKey.from_private_bytes(b"o" * 32)


def server(address, model, key):
	return SimpleNamespace(address=address, model=model, get_password=lambda field, raise_exception=True: key)


@pytest.fixture
def frappe(monkeypatch):
	with mock.patch.object(model_servers, "frappe") as frappe:
		frappe.AuthenticationError = type("AuthenticationError", (Exception,), {})
		frappe.get_single.return_value.get.return_value = [
			server("https://api.openai.com/v1", "gpt-5", "sk-first"),
			server("http://ollama:11434/v1", "llama3", None),
		]
		frappe.get_all.return_value = [SimpleNamespace(name="mail-drafter", effort="High")]
		monkeypatch.setattr(model_servers, "agno_key", lambda: AGNO_KEY)
		yield frappe


def call_with(frappe, note):
	frappe.get_request_header.side_effect = lambda name: note if name == "X-Hub-Agno-Note" else None

	return model_servers.model_servers()


def note_of(key):
	return jwt.encode({"sub": "agno", "aud": "hub-erp", "exp": int(time.time()) + 60}, key, algorithm="EdDSA")


def test_agnos_signed_call_gets_the_servers_in_order_with_their_keys_and_each_agents_effort(frappe):
	assert call_with(frappe, note_of(AGNO_KEY)) == {
		"servers": [
			{"address": "https://api.openai.com/v1", "key": "sk-first", "model": "gpt-5"},
			{"address": "http://ollama:11434/v1", "key": "", "model": "llama3"},
		],
		"efforts": {"mail-drafter": "high"},
	}


@pytest.mark.parametrize("note", [None, "not-a-note"], ids=["no header", "garbage"])
def test_a_call_with_no_good_note_gets_no_key(frappe, note):
	with pytest.raises(frappe.AuthenticationError):
		call_with(frappe, note)

	frappe.get_single.assert_not_called()


def test_a_note_another_key_signed_gets_no_key(frappe):
	with pytest.raises(frappe.AuthenticationError):
		call_with(frappe, note_of(OTHER_KEY))

	frappe.get_single.assert_not_called()
