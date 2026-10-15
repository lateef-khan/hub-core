# License: MIT

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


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
