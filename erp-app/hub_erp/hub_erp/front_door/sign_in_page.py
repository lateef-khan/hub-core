# License: MIT
"""A company's own sign-in page at `/login`, in place of the look of Frappe's (docs/sign-in-page.md).

The company app names its page under `hub_erp_sign_in_page` in its `hooks.py`: a script and a stylesheet it builds,
for example a frappe-ui page. A page renderer (the `page_renderer` hook) answers for `/login` with Hub Core's page
`www/hub_sign_in.html`, which runs Frappe's own `login.get_context` (so a signed-in person is sent on as Frappe does),
hands the company page Frappe's values, and loads the company's script and stylesheet. Signing in stays Frappe's: the
page calls Frappe's own whitelisted methods, so the email link, its expiry, the rate limit, the password lock and the
Administrator break-glass do not change.

Frappe's own page stays when no company app names a page, and on a site that signs in a way a company page does not
draw: two-factor, LDAP, or an enabled Social Login Key. A renderer is asked about every address, so the address is
checked first and the database read only for `/login`.
"""

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from frappe.website.page_renderers.template_page import TemplatePage

from hub_erp.shared.company_hooks import hook_settings

SIGN_IN_PAGE_KEY = "hub_erp_sign_in_page"
LOGIN = "login"

# `www/hub_sign_in.html`: the page the company's page mounts in.
TEMPLATE = "hub_sign_in"


def company_sign_in_page() -> dict[str, str]:
	"""The company page's `script` and `style`, the last installed app's. Empty when no app names one."""
	return hook_settings(SIGN_IN_PAGE_KEY)


def draws_sign_in() -> bool:
	"""Whether `/login` is the company's page: an app names one, and the site signs in only in ways it draws."""
	if not company_sign_in_page().get("script"):
		return False

	return not _signs_in_another_way()


def _signs_in_another_way() -> bool:
	"""Two-factor, LDAP or a social login: Frappe's own page draws these, a company page does not. The two settings
	are Check fields, 0 or 1."""
	if frappe.get_system_settings("enable_two_factor_auth"):
		return True

	if frappe.db.get_single_value("LDAP Settings", "enabled"):
		return True

	return bool(frappe.get_all("Social Login Key", filters={"enable_social_login": 1}, limit=1))


class CompanySignInPage(BaseRenderer):
	"""Renders the company's sign-in page at `/login` (`page_renderer` in hooks.py)."""

	def can_render(self) -> bool:
		return self.path == LOGIN and draws_sign_in()

	def render(self):
		page = TemplatePage(TEMPLATE, self.http_status_code)
		# The page is `/login`: its canonical link and the body's `data-path` say so.
		page.path = LOGIN

		return page.render()
