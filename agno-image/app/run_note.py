"""Keep each request's run note for the agent's ERP calls in that request (hub_agno.RUN_NOTE).

The run note is the signed JWT that the request signs in with (`Authorization: Bearer <note>`, or the bare note): the
ERP's, or the Hub program's for the chat and the phone. It is read as Agno's own JWT check reads it, from the first
`Authorization` header, and that check has verified it before any agent runs. The model never sees it. Read
agno-image/README.md, "Ask AI".
"""

from collections.abc import Mapping

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from hub_agno import RUN_NOTE

PROGRAM_KEY_SETTING = "PROGRAM_JWT_VERIFICATION_KEY"


def verification_keys(erp_key: str, environ: Mapping[str, str]) -> list[str]:
	"""Return the public keys Agno checks a run note with: the ERP's, and the Hub program's when
	PROGRAM_JWT_VERIFICATION_KEY is set, so the chat and the phone can run an agent with their own note."""
	program_key = environ.get(PROGRAM_KEY_SETTING, "").strip()

	return [erp_key, program_key] if program_key else [erp_key]


def keep_run_note(app: ASGIApp) -> ASGIApp:
	async def with_run_note(scope: Scope, receive: Receive, send: Send) -> None:
		authorization = Headers(scope=scope).get("authorization", "")
		note = authorization[7:] if authorization.lower().startswith("bearer ") else authorization
		token = RUN_NOTE.set(note.strip())

		try:
			await app(scope, receive, send)
		finally:
			RUN_NOTE.reset(token)

	return with_run_note
