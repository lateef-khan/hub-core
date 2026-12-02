# License: MIT
"""The page that holds the company's sign-in page (front_door/sign_in_page.py serves it at `/login`).

It runs the framework's own `login.get_context` first (its values are numbers already: the framework reads the Check fields with `cint`): a signed-in person is sent on there, by the framework's rule, and the brand
and sign-in values come from the framework's one read of them. `hub_sign_in_boot` hands the company page what it draws from
(docs/erp-app/sign-in-page.md, "What the page gets"). At its own address the page is not found when `/login` is the framework's.
"""

from urllib.parse import urlparse

import frappe
from frappe.www.login import get_context as frappe_login_context
from frappe.www.login import sanitize_redirect

from hub_erp.front_door.sign_in_page import company_sign_in_page, draws_sign_in

no_cache = 1
sitemap = 0

# What the framework's `send_login_link` uses when System Settings has no link lifetime.
FRAPPE_LINK_MINUTES = 10

# `/login?link=expired`: where Hub Core's `login_via_key` sends a failed email link (front_door/sign_in_link.py).
LINK_EXPIRED = "expired"


def get_context(context):
	if not draws_sign_in():
		raise frappe.PageDoesNotExistError

	frappe_login_context(context)
	args = frappe.local.request.args

	context.hub_sign_in_page = company_sign_in_page()
	# Not named `boot`: the base template's own `boot` is the framework's.
	context.hub_sign_in_boot = {
		"app_name": context.app_name,
		"logo": context.logo,
		"login_label": context.login_label,
		"login_with_email_link": bool(context.login_with_email_link),
		"password_sign_in": not context.disable_user_pass_login,
		"signup": not context.disable_signup,
		"link_minutes": frappe.get_system_settings("login_with_email_link_expiry") or FRAPPE_LINK_MINUTES,
		"redirect_to": same_site_redirect(args.get("redirect-to")),
		"link_expired": args.get("link") == LINK_EXPIRED,
		"two_factor": two_factor(),
		# The framework sets these two only when they are on: each enabled Social Login Key with its sign-in URL, and LDAP's method.
		"ldap": getattr(context, "ldap_settings", None),
		"social_logins": context.provider_logins,
	}

	return context


def two_factor() -> dict[str, str] | None:
	"""The two-factor method when System Settings turns it on (a Check field, 0 or 1), else None. The framework's own
	`/api/method/login` asks for the code: its answer names the method again for the person signing in."""
	if not frappe.get_system_settings("enable_two_factor_auth"):
		return None

	return {"method": frappe.get_system_settings("two_factor_method")}


def same_site_redirect(redirect: str | None) -> str | None:
	"""`redirect` when it stays on this site, else None.

	The framework's `sanitize_redirect` refuses only another host, and passes `javascript:...` or `/\\evil.example` (a
	browser reads `/\\` as `//`). Browsers drop tabs and newlines and read `\\` as `/`, so those refuse too."""
	redirect = sanitize_redirect(redirect)
	if not redirect or "\\" in redirect or any(ord(char) < 0x20 or ord(char) == 0x7F for char in redirect):
		return None

	if redirect.startswith("/"):
		return None if redirect.startswith("//") else redirect

	parsed = urlparse(redirect)

	return redirect if parsed.scheme in ("http", "https") and parsed.netloc else None
