# License: MIT
"""API calls: which request lines of the framework's monitor become spans, and how the caller signed in
(docs/erp-app/traces.md, "API calls").

The framework's monitor writes a line for each request too. A request line is kept only when all of these hold:

1. Its path is `/api/method/<name>` or `/api/v2/method/<name>`, where `<name>` is a dotted method name of at most 128
   characters. Any other path can hold a document's name (a User's name is an email address), so it is never kept.
2. Its answer is not a 404 (a probe of a method that does not exist).
3. The caller did not sign in with a Desk session (it used an API key, an OAuth bearer token, basic auth, or no sign-in);
   or the call recorded an item (`record_item`); or an app lists the method under `hub_erp_recorded_methods`.

The line's IP address is dropped on parse (types/monitor_line.py). The framework keeps no query string, user or body in
the line, and Hub Core adds none: only how the caller signed in, from the request's headers (`note_auth`).
"""

import logging
import re
from collections.abc import Iterable

import frappe
from frappe.monitor import add_data_to_monitor
from pydantic import ValidationError

from hub_erp.traces import privacy
from hub_erp.traces.names import AUTH_KEY, RECORDED_METHODS_HOOK
from hub_erp.traces.types.monitor_line import MonitorLine
from hub_erp.traces.types.recorded_methods import RECORDED_METHODS

REQUEST = "request"
METHOD_PATH = re.compile(r"/api(?:/v2)?/method/([A-Za-z_][\w.]*)", re.ASCII)
NOT_FOUND = 404

# How a caller signed in (`hub_core.request.auth`). The framework reads an `Authorization` header of two words: `token`
# (an API key and secret), `bearer` (an OAuth token) or `basic` (an API key and secret, encoded). With none, a `sid`
# cookie other than the guest's is a Desk session.
TOKEN = "token"
BEARER = "bearer"
BASIC = "basic"
SESSION = "session"
GUEST = "guest"
SCHEMES = {"token": TOKEN, "bearer": BEARER, "basic": BASIC}
AUTH_KINDS = frozenset({TOKEN, BEARER, BASIC, SESSION, GUEST})
# The framework's sid of a visitor who has not signed in.
GUEST_SID = "Guest"

logger = logging.getLogger(__name__)


def method_name(path: str) -> str | None:
	"""The method an API method path calls, or None for any other path."""
	match = METHOD_PATH.fullmatch(path or "")
	if match is None or len(match[1]) > privacy.MAX_TEXT:
		return None
	return match[1]


def auth_kind(authorization: str, sid: str | None) -> str:
	"""How the caller claims to sign in, from the scheme of its `Authorization` header and whether it sends a Desk
	session's `sid` cookie; never from their values. It runs before the framework checks them, so it is the claimed
	kind."""
	parts = authorization.split(" ")
	if len(parts) == 2 and parts[0].lower() in SCHEMES:
		return SCHEMES[parts[0].lower()]
	return SESSION if sid and sid != GUEST_SID else GUEST


def note_auth() -> None:
	"""The framework's `before_request` hook (hooks.py): puts how the caller signed in in the monitor line of an API
	method call. It does nothing with the monitor off, and never raises into the request."""
	try:
		request = frappe.request
		if method_name(request.path) is None:
			return
		add_data_to_monitor(
			**{AUTH_KEY: auth_kind(request.headers.get("Authorization", ""), request.cookies.get("sid"))}
		)
	except Exception:
		logger.exception("How the caller signed in could not be noted in the monitor line")


def recorded_methods() -> tuple[str, ...]:
	"""The method names and name prefixes every app lists under `hub_erp_recorded_methods`."""
	try:
		listed = RECORDED_METHODS.validate_python(frappe.get_hooks(RECORDED_METHODS_HOOK) or [])
	except ValidationError:
		logger.warning("An app's %s is not a list of method names; it is ignored", RECORDED_METHODS_HOOK)
		return ()
	return tuple(name for name in listed if name)


def kept(line: MonitorLine, listed: Iterable[str]) -> bool:
	"""Whether a request line becomes a span: the rules at the top of this module. `listed` is `recorded_methods()`."""
	if line.transaction_type != REQUEST or line.request is None:
		return False

	name = method_name(line.request.path)
	if name is None or line.request.status_code == NOT_FOUND:
		return False

	outside_the_desk = line.hub_core_auth in AUTH_KINDS - {SESSION}
	return outside_the_desk or bool(line.hub_core_items) or any(name.startswith(prefix) for prefix in listed)
