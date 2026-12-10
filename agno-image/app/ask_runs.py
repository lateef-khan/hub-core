"""Let a person's run note start one Ask AI run, the one the ERP signed it for (docs/erp-app/ask-ai/agno.md).

The browser posts the run to the agent's AG-UI route itself, through the ERP's nginx, with the note the ERP's start
route signed. Agno's own JWT check verifies the note and runs as its person. This check, in front of it, refuses a run
that is not the one in the note: another agent, thread or run id, a browser tool, another user, a note made more than
START_SECONDS ago, or a run id that has started already. A note no key signed goes on to Agno's own check, which
refuses it.
"""

import re
import time
from urllib.parse import unquote

import jwt
from ag_ui.core import RunAgentInput
from pydantic import ValidationError
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ASK_ROUTE = re.compile(r"^/ask/([^/]+)/agui$")
START_SECONDS = 30
ALGORITHM = "EdDSA"
AUDIENCE = "hub-agno"
PERSON = "person"


def check_ask_runs(app: ASGIApp, keys: list[str]) -> ASGIApp:
	"""Wrap the AgentOS `app` so that each AG-UI run needs a person's note, checked with `keys`, for that very run."""
	started: dict[str, float] = {}

	async def checked(scope: Scope, receive: Receive, send: Send) -> None:
		route = ASK_ROUTE.match(scope.get("path", "")) if scope["type"] == "http" else None

		if not route or scope["method"] != "POST":
			await app(scope, receive, send)
			return

		body = await read_body(receive)
		authorization = Headers(scope=scope).get("authorization", "")
		note = authorization[7:] if authorization.lower().startswith("bearer ") else authorization
		refusal = refusal_of(note.strip(), body, unquote(route[1]), keys, started, time.time())

		if refusal:
			await JSONResponse({"detail": refusal}, status_code=403)(scope, receive, send)
			return

		await app(scope, replay(body, receive), send)

	return checked


def refusal_of(
	note: str, body: bytes, agent: str, keys: list[str], started: dict[str, float], now: float
) -> str | None:
	"""Return why the run in `body` may not start with `note`, or None. A run that starts is kept in `started` until
	its note may start no run."""
	claims = signed_claims(note, keys)

	if claims is None:
		return None

	try:
		run = RunAgentInput.model_validate_json(body)
	except ValidationError:
		return None

	refusal = note_refusal(claims, agent, now) or run_refusal(run, claims)

	if refusal:
		return refusal

	for old, until in list(started.items()):
		if until < now:
			del started[old]

	if run.run_id in started:
		return "This run has started already."

	started[run.run_id] = claims["iat"] + START_SECONDS

	return None


def note_refusal(claims: dict, agent: str, now: float) -> str | None:
	"""Return why the note's claims may not start a run of `agent` now, or None."""
	actor = claims.get("act")
	made = claims.get("iat")

	if claims.get("kind") != PERSON or not claims.get("run") or not claims.get("thread"):
		return "Only a person's run note for one chat run may start an Ask AI run."

	if not isinstance(actor, dict) or actor.get("sub") != agent:
		return f"The run note is not for the agent {agent}."

	if not isinstance(made, int) or not now - START_SECONDS <= made <= now + START_SECONDS:
		return f"The run note may start a run only in the {START_SECONDS} seconds after the ERP made it."

	return None


def run_refusal(run: RunAgentInput, claims: dict) -> str | None:
	"""Return why `run` is not the run the note's claims name, or None."""
	props = run.forwarded_props

	if (run.run_id, run.thread_id) != (claims["run"], claims["thread"]):
		return "The run is not the one the run note names."

	if run.tools:
		return "An Ask AI run takes no tool from the browser."

	if props and (not isinstance(props, dict) or props.get("user_id", claims["sub"]) != claims["sub"]):
		return "The run names another user than its run note."

	return None


def signed_claims(note: str, keys: list[str]) -> dict | None:
	"""Return the claims of `note` when one of the public `keys` signed it and it is in time, or None."""
	for key in keys:
		try:
			return jwt.decode(note, key, algorithms=[ALGORITHM], audience=AUDIENCE)
		except jwt.InvalidTokenError:
			continue

	return None


async def read_body(receive: Receive) -> bytes:
	body = b""
	more = True

	while more:
		message = await receive()

		if message["type"] != "http.request":
			break

		body += message.get("body", b"")
		more = message.get("more_body", False)

	return body


def replay(body: bytes, receive: Receive) -> Receive:
	"""Return a `receive` that gives the body read already, then the client's own messages (its disconnect)."""
	sent = False

	async def again() -> Message:
		nonlocal sent

		if sent:
			return await receive()

		sent = True

		return {"type": "http.request", "body": body, "more_body": False}

	return again
