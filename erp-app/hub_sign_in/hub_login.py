# License: MIT
"""Where a signed-out visitor goes: the Hub's sign-in page, so the Hub can sign them in.

The Hub frames this site. A frame that lands on the Hub's sign-in page with `?app=erp` asks the Hub
for a one-time sign-in note, and the note signs the visitor in here. Without `hub_login_url` the
site keeps its own sign-in form.

Nothing here imports Frappe.
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

APP = "erp"
LOGIN_PATH = "/login"


def hub_login_location(value: object) -> str | None:
	"""`value` with `app=erp` in its query, or None if `value` is not an absolute http(s) URL.

	Any `app` already in the query is replaced: this site is the ERP, whatever the setting says.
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
	query.append(("app", APP))
	return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(query), ""))


def goes_to_hub(method: str, path: str, user: str | None, local: str | None) -> bool:
	"""Whether a request is a signed-out visitor opening the sign-in page.

	`?local=1` keeps the site's own form, for the back-door admin. The path is matched after
	collapsing repeated slashes and trimming one trailing slash, so `//login` and `/login/` count.
	"""
	return method == "GET" and _normalized(path) == LOGIN_PATH and user == "Guest" and local != "1"


def _normalized(path: str) -> str:
	return re.sub(r"(.)/\Z", r"\1", re.sub(r"/{2,}", "/", path))
