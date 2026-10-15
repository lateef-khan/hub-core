# License: MIT

from urllib.parse import urlsplit


def normalize_origin(value: object) -> str | None:
	"""The Hub's origin as `scheme://host[:port]`, or None if `value` is not one.

	`postMessage` to a wrong or missing origin must never fall back to "*".
	"""
	if not isinstance(value, str):
		return None
	try:
		parts = urlsplit(value.strip())
		parts.port  # noqa: B018 - raises on a bad port
	except ValueError:
		return None
	if parts.scheme not in ("http", "https") or not parts.hostname:
		return None
	if parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
		return None
	return f"{parts.scheme}://{parts.netloc}"
