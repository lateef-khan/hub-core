"""Keep each request's run note for the agent's ERP calls in that request (hub_agno.RUN_NOTE).

The run note is the ERP's signed JWT that the request signs in with (`Authorization: Bearer <note>`); Agno's own JWT check
has verified it before any agent runs. The model never sees it. Read agno-image/README.md, "Ask AI".
"""

from starlette.types import ASGIApp, Receive, Scope, Send

from hub_agno import RUN_NOTE


def keep_run_note(app: ASGIApp) -> ASGIApp:
	async def with_run_note(scope: Scope, receive: Receive, send: Send) -> None:
		authorization = dict(scope.get("headers") or []).get(b"authorization", b"").decode()
		scheme, _, note = authorization.partition(" ")
		token = RUN_NOTE.set(note if scheme.lower() == "bearer" else "")

		try:
			await app(scope, receive, send)
		finally:
			RUN_NOTE.reset(token)

	return with_run_note
