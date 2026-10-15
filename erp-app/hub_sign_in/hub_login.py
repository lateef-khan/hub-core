# License: MIT
"""Where a signed-out visitor goes: the Hub's sign-in page, so the Hub can sign them in.

The Hub frames this site once per app (the site's `hub_apps`: app id to landing path). A frame that
lands on the Hub's sign-in page with `?app=<id>` asks the Hub for a one-time sign-in note for that
app, and the note signs the visitor in here and lands on that app's path. Without `hub_login_url`
the site keeps its own sign-in form.

Nothing here imports Frappe.
"""

import json
import re
from collections.abc import Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

LOGIN_PATH = "/login"

# What the site did before it had `hub_apps`: one app, the desk.
DEFAULT_APPS: Mapping[str, str] = {"erp": "/desk"}
# The app a guest `/login` is for when nothing says which (no `hub_default_app`, no `redirect-to`).
FALLBACK_APP = "erp"

# The same shape the Launcher accepts for an app id (`isHubAppId`).
_APP_ID = re.compile(r"[a-z][a-z0-9-]*")
# A local path below the root: no scheme or host, no `//`, no backslash, no query or fragment.
_APP_PATH = re.compile(r"/[^\s\\?#/][^\s\\?#]*")


def parse_hub_apps(value: object) -> dict[str, str]:
	"""The site's `hub_apps` as app id to landing path.

	Unset gives `DEFAULT_APPS`. A JSON string (what `bench set-config` stores) or a dict is read; an
	entry whose id or path is not well formed is dropped, and anything else gives no apps at all, so
	every note is refused rather than guessed at.
	"""
	if value is None:
		return dict(DEFAULT_APPS)
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			return {}
	if not isinstance(value, dict):
		return {}
	return {
		app: path
		for app, path in value.items()
		if isinstance(app, str)
		and _APP_ID.fullmatch(app)
		and isinstance(path, str)
		and _APP_PATH.fullmatch(path)
	}


def default_app(value: object, apps: Mapping[str, str]) -> str:
	"""The app a guest `/login` with no other hint is for: `hub_default_app` if the site lists it, else `erp`."""
	if isinstance(value, str) and value in apps:
		return value
	return FALLBACK_APP


def hub_login_location(value: object, app: str) -> str | None:
	"""`value` with `app=<app>` in its query, or None if `value` is not an absolute http(s) URL.

	Any `app` already in the query is replaced: the site, not the setting, knows which app is asking.
	"""
	if not isinstance(value, str):
		return None
	try:
		parts = urlsplit(value.strip())
		parts.port  # noqa: B018 - raises on a bad port
	except ValueError:
		return None
	if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
		return None

	query = [(key, item) for key, item in parse_qsl(parts.query, keep_blank_values=True) if key != "app"]
	query.append(("app", app))
	return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(query), ""))


def hub_app_for_request(
	method: str,
	path: str,
	user: str | None,
	local: str | None,
	redirect_to: str | None,
	apps: Mapping[str, str],
	default: str,
) -> str | None:
	"""The app a signed-out visitor is asking for, or None when the request stays on the site.

	Two requests count, both a signed-out GET:

	- The app's own page, such as `/crm` or `/crm/leads`. Frappe CRM answers a guest with a
	  "not permitted" page rather than a redirect, so the site has to send the visitor on.
	- The sign-in page. The app is the one `redirect-to` points into (Frappe CRM sends its guests to
	  `/login?redirect-to=/crm`), else `default`. `?local=1` keeps the site's own form, for the
	  back-door admin.

	Paths are matched after collapsing repeated slashes and trimming one trailing slash, so `//login`
	and `/login/` count.
	"""
	if method != "GET" or user != "Guest":
		return None

	path = _normalized(path)
	if path == LOGIN_PATH:
		if local == "1":
			return None
		return app_for_path(_local_path(redirect_to), apps) or default
	return app_for_path(path, apps)


def app_for_path(path: str | None, apps: Mapping[str, str]) -> str | None:
	"""The app whose landing path is `path` or a parent of it (the deepest such path wins)."""
	if not path:
		return None
	matches = [(app, root) for app, root in apps.items() if path == root or path.startswith(f"{root}/")]
	return max(matches, key=lambda match: len(match[1]))[0] if matches else None


def _local_path(value: str | None) -> str | None:
	"""The path of a same-site `redirect-to`, normalised; None for anything with a host or no path."""
	if not value:
		return None
	try:
		parts = urlsplit(value)
	except ValueError:
		return None
	if parts.scheme or parts.netloc:
		return None
	return _normalized(parts.path)


def _normalized(path: str) -> str:
	return re.sub(r"(.)/\Z", r"\1", re.sub(r"/{2,}", "/", path))
