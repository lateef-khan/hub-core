# License: MIT
"""A company's own sign-in page at `/login`, in place of the look of the framework's (docs/erp-app/sign-in-page.md).

The company app names its page under `hub_erp_sign_in_page` in its `hooks.py`: a script and a stylesheet it builds,
for example a framework UI kit page. A page renderer (the `page_renderer` hook) answers for `/login` with Hub Core's page
`www/hub_sign_in.html`, which runs the framework's own `login.get_context` (so a signed-in person is sent on as the framework does),
hands the company page the framework's values, and loads the company's script and stylesheet. Signing in stays the framework's: the
page calls the framework's own whitelisted methods, so the email link, its expiry, the rate limit, the password lock and the
Administrator break-glass do not change.

The framework's own page stays only when no company app names a page. A company that names one draws every sign-in method
the site turns on (two-factor, LDAP, social logins, password, email link): the shell hands it the facts for each.
A renderer is asked about every address, so the address is checked first and the hooks read only for `/login`.
"""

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
	"""Whether `/login` is the company's page: an app names one."""
	return bool(company_sign_in_page().get("script"))


class CompanySignInPage(BaseRenderer):
	"""Renders the company's sign-in page at `/login` (`page_renderer` in hooks.py)."""

	def can_render(self) -> bool:
		return self.path == LOGIN and draws_sign_in()

	def render(self):
		page = TemplatePage(TEMPLATE, self.http_status_code)
		# The page is `/login`: its canonical link and the body's `data-path` say so.
		page.path = LOGIN

		return page.render()
