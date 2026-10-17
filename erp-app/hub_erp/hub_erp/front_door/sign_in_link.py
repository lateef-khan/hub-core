# License: MIT
"""The address in the "Login with email link" email: `<site>/signin?key=...`, not Frappe's own.

Frappe 16 mails `<site>/api/method/frappe.www.login.login_via_key?key=...`. The email template
(`templates/emails/login_with_email_link.html`) calls `short_sign_in_link` on that link. The short
address is a `website_redirects` rule in `hooks.py` that forwards, key and all, to Frappe's
`login_via_key`, so the key check, the expiry and the redirect after sign-in stay Frappe's. The old
address keeps working, so a link sent before this app was installed stays valid.
"""

from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

SIGN_IN_PATH = "/signin"


def short_sign_in_link(link: str | None) -> str | None:
	"""Jinja method (hook `jinja`). The same site, scheme and key as `link`, on the short path.

	Returns `link` unchanged when it holds no single key, so a Frappe upgrade that changes the link
	still sends a link that works.
	"""
	if not link:
		return link
	parts = urlsplit(link)
	keys = parse_qs(parts.query).get("key", [])
	if len(keys) != 1:
		return link
	return urlunsplit((parts.scheme, parts.netloc, SIGN_IN_PATH, urlencode({"key": keys[0]}), ""))
