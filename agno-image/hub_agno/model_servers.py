"""The company's model servers and each agent's effort, read from the ERP's AI Settings every minute
(docs/erp-app/ai-settings.md).

The ERP is the only home of the model keys. Agno signs each read with its own key, ERP_SIGNING_KEY, which the ERP's
setup writes; a read that fails keeps the last list, so a short ERP outage does not stop the agents.
"""

import base64
import logging
import threading
import time

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from hub_agno.types.call_error import CallError
from hub_agno.types.model_settings import ModelSettings
from hub_agno.types.model_settings_answer import ModelSettingsAnswer

ERP_URL = "http://erpnext:8080"
METHOD = "/api/method/hub_erp.ai_settings.model_servers.model_servers"
NOTE_HEADER = "X-Hub-Agno-Note"
NOTE_AUDIENCE = "hub-erp"
NOTE_SUBJECT = "agno"
NOTE_SECONDS = 60
READ_EVERY_SECONDS = 60
READ_TIMEOUT_SECONDS = 10

log = logging.getLogger(__name__)
_current = ModelSettings()


def current_settings() -> ModelSettings:
	return _current


def keep_settings(settings: ModelSettings) -> None:
	global _current
	_current = settings


def signing_key(seed: str) -> Ed25519PrivateKey:
	"""Return Agno's key from the base64 seed in ERP_SIGNING_KEY, or stop and name the setting."""
	try:
		return Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed.strip(), validate=True))
	except ValueError:
		raise SystemExit(
			"ERP_SIGNING_KEY is not Agno's key: 32 bytes in base64, as `just erpnext setup` writes it."
		) from None


def signed_note(key: Ed25519PrivateKey, now: float) -> str:
	claims = {"sub": NOTE_SUBJECT, "aud": NOTE_AUDIENCE, "exp": int(now) + NOTE_SECONDS}

	return jwt.encode(claims, key, algorithm="EdDSA")


def read_settings(client: httpx.Client, erp_url: str, key: Ed25519PrivateKey) -> ModelSettings:
	"""Read the model servers from the ERP, or raise CallError. The error never holds a key."""
	try:
		answer = client.get(
			f"{erp_url.rstrip('/')}{METHOD}",
			headers={NOTE_HEADER: signed_note(key, time.time())},
			timeout=READ_TIMEOUT_SECONDS,
		)
	except httpx.HTTPError as error:
		raise CallError(
			f"The ERP did not answer the read of the model servers: {type(error).__name__}."
		) from None

	if answer.status_code != httpx.codes.OK:
		raise CallError(f"The ERP refused the read of the model servers: HTTP {answer.status_code}.")

	try:
		return ModelSettingsAnswer.model_validate_json(answer.content).message
	except ValidationError as error:
		where = ".".join(str(part) for part in error.errors()[0]["loc"])
		raise CallError(f"The ERP's model servers are not of the shape Agno reads, at {where}.") from None


def read_once(client: httpx.Client, erp_url: str, key: Ed25519PrivateKey) -> None:
	"""Keep the ERP's model servers, or log why not and keep the last ones."""
	try:
		keep_settings(read_settings(client, erp_url, key))
	except CallError as error:
		log.warning("%s Agno keeps the model servers it read last.", error)


def start_reading(erp_url: str, key: Ed25519PrivateKey) -> threading.Thread:
	"""Read the model servers now, then every minute, in a thread of their own."""

	def read_forever() -> None:
		with httpx.Client() as client:
			while True:
				read_once(client, erp_url, key)
				time.sleep(READ_EVERY_SECONDS)

	thread = threading.Thread(target=read_forever, name="model-servers", daemon=True)
	thread.start()

	return thread
