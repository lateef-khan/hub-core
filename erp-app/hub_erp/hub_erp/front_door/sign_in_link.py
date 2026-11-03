# License: MIT
"""The address in the "Login with email link" email: `<site>/signin?key=...`, not Frappe's own.

Frappe 16 mails `<site>/api/method/frappe.www.login.login_via_key?key=...`. The email template
(`templates/emails/login_with_email_link.html`) calls `short_sign_in_link` on that link. The short
address is a `website_redirects` rule in `hooks.py` that forwards, key and all, to Frappe's
`login_via_key`, so the key check and the expiry stay Frappe's. The old
address keeps working, so a link sent before this app was installed stays valid.

After the link signs a person in, Frappe sends them to the first app's home (ERPNext's Setup Home), not to the
home page of their role, which only its password sign-in reads. `login_via_key` (hook
`override_whitelisted_methods`) lets Frappe do the sign-in, then sends a person whose role has a home page there,
as the password sign-in does. A contractor user goes to their home page (`service/contractors/contractor_user.home_page`,
which the password sign-in reads through the hook `get_website_user_home_page`); another Supplier keeps Frappe's landing.
"""

from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import frappe
from frappe.utils import get_url
from frappe.website.utils import get_home_page
from frappe.www.login import login_via_key as frappe_login_via_key

from hub_erp.service.contractors.contractor_user import home_page as contractor_home_page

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


@frappe.whitelist(allow_guest=True, methods=["GET"])
def login_via_key(key: str) -> None:
	"""Frappe's `login_via_key`, with its key check and rate limit, then the role's home page for a desk user."""
	frappe_login_via_key(key)
	if frappe.local.response.get("type") != "redirect" or frappe.session.user == "Guest":
		return
	if page := contractor_home_page():
		frappe.local.response["location"] = get_url("/" + page)
		return
	if frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
		return
	if not frappe.get_all(
		"Role", filters={"name": ["in", frappe.get_roles()], "home_page": ["is", "set"]}, limit=1
	):
		return
	frappe.local.response["location"] = get_url("/" + get_home_page())
