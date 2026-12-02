# License: MIT
"""The address in the "Login with email link" email: `<site>/signin?key=...`, not the framework's own.

The framework version 16 mails `<site>/api/method/frappe.www.login.login_via_key?key=...`. The email template
(`templates/emails/login_with_email_link.html`) calls `short_sign_in_link` on that link. The short
address is a `website_redirects` rule in `hooks.py` that forwards, key and all, to the framework's
`login_via_key`, so the key check and the expiry stay the framework's. The old
address keeps working, so a link sent before this app was installed stays valid.

After the link signs a person in, the framework sends them to the first app's home (the ERP's Setup Home), not to the
home page of their role, which only its password sign-in reads. `login_via_key` (hook
`override_whitelisted_methods`) lets the framework do the sign-in, then sends a person whose role has a home page there,
as the password sign-in does. Anyone else, a contractor user included, keeps the framework's landing.

A bad or expired key gets the framework's plain "Not Permitted" message page. When `/login` is a company's sign-in page
(sign_in_page.py), the person goes to `/login?link=expired` instead, so that page shows its "link no longer works"
state and a way to get a new link.
"""

from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import frappe
from frappe.utils import get_url
from frappe.website.utils import get_home_page
from frappe.www.login import login_via_key as frappe_login_via_key

from hub_erp.front_door.sign_in_page import draws_sign_in

SIGN_IN_PATH = "/signin"
LINK_EXPIRED_PATH = "/login?link=expired"


def short_sign_in_link(link: str | None) -> str | None:
	"""Jinja method (hook `jinja`). The same site, scheme and key as `link`, on the short path.

	Returns `link` unchanged when it holds no single key, so a framework upgrade that changes the link
	still sends a link that works.
	"""
	if not link:
		return link
	parts = urlsplit(link)
	keys = parse_qs(parts.query).get("key", [])
	if len(keys) != 1:
		return link
	return urlunsplit((parts.scheme, parts.netloc, SIGN_IN_PATH, urlencode({"key": keys[0]}), ""))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def login_via_key(key: str) -> None:
	"""The framework's `login_via_key`, with its key check and rate limit, then the role's home page for a desk user, or the
	company sign-in page's "link expired" state for a key that signed no one in."""
	frappe_login_via_key(key)
	if frappe.local.response.get("type") != "redirect" or frappe.session.user == "Guest":
		if draws_sign_in():
			frappe.local.response.update(type="redirect", location=get_url(LINK_EXPIRED_PATH))

		return
	if frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
		return
	if not frappe.get_all(
		"Role", filters={"name": ["in", frappe.get_roles()], "home_page": ["is", "set"]}, limit=1
	):
		return
	frappe.local.response["location"] = get_url("/" + get_home_page())
