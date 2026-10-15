# License: MIT
"""Where a signed-out visitor goes: the Hub's sign-in page, so the Hub can sign them in.

The Hub frames this site once per app (the site's `hub_apps`: app id to landing path). A frame that
lands on the Hub's sign-in page with `?app=<id>` asks the Hub for a one-time sign-in note for that
app, and the note signs the visitor in here and lands on that app's path. Without `hub_login_url`
the site keeps its own sign-in form.

Nothing here imports Frappe.
"""

import re
from collections.abc import Mapping
from urllib.parse import urlsplit

LOGIN_PATH = "/login"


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
