# License: MIT
"""The seams of the company sign-in page: the page renderer that answers for `/login` (`CompanySignInPage`), and the
context of the page that holds the company's page (`www/hub_sign_in.py`).

What `/login` of the framework version 16 does is from `frappe/www/login.py`: `get_context` sends a signed-in person on with
`frappe.Redirect`, sets `provider_logins` for each usable Social Login Key and `ldap_settings` when LDAP is on, and
`send_login_link` uses 10 minutes when System Settings has no link lifetime. Two-factor is System Settings'
`enable_two_factor_auth` and `two_factor_method` (`frappe/twofactor.py`)."""

from contextlib import ExitStack
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlparse

import pytest

from hub_erp.front_door import sign_in_page
from hub_erp.shared import company_hooks
from hub_erp.www import hub_sign_in

COMPANY_PAGE = {
	"script": ["/assets/acme_custom/sign_in/sign_in.js"],
	"style": ["/assets/acme_custom/sign_in/sign_in.css"],
}


class PageDoesNotExist(Exception):
	pass


class Redirect(Exception):
	pass


def a_site(company_page=COMPANY_PAGE, two_factor=0, two_factor_method="OTP App", expiry=10):
	"""A stand-in for the framework, for a site with these settings. The hook is gathered as the framework gathers a dict key."""
	frappe = mock.MagicMock()
	frappe.get_hooks.side_effect = lambda key: company_page if key == "hub_erp_sign_in_page" else []
	system_settings = {
		"enable_two_factor_auth": two_factor,
		"two_factor_method": two_factor_method,
		"login_with_email_link_expiry": expiry,
	}
	frappe.get_system_settings.side_effect = system_settings.get
	frappe.PageDoesNotExistError = PageDoesNotExist

	return frappe


@pytest.fixture
def on_site():
	"""`on_site(**settings)` runs the rest of the test on a site with those settings."""
	with ExitStack() as stack:

		def use(**settings):
			frappe = a_site(**settings)
			for module in (company_hooks, hub_sign_in):
				stack.enter_context(mock.patch.object(module, "frappe", frappe))

			return frappe

		yield use


def renders_login(path="login"):
	return sign_in_page.CompanySignInPage(path).can_render()


def test_the_company_page_answers_for_login(on_site):
	on_site()
	assert renders_login() is True


def test_it_answers_for_no_other_address(on_site):
	on_site()
	assert renders_login("signin") is False


def test_with_no_company_page_frappes_own_login_stays(on_site):
	on_site(company_page={})
	assert renders_login() is False


def test_with_two_factor_on_login_is_still_the_company_page(on_site):
	on_site(two_factor=1)
	assert renders_login() is True


def test_the_page_is_drawn_as_the_login_address(on_site):
	on_site()
	assert sign_in_page.CompanySignInPage("login").render() == "rendered login as 200"


# The context of the shell, www/hub_sign_in.py.


GOOGLE = {
	"name": "google",
	"provider_name": "Google",
	"auth_url": "https://accounts.google.com/o/oauth2/auth?client_id=1&state=abc",
	"icon": "<img src='/assets/frappe/icons/social/google.svg' alt='Google'>",
}

LDAP = {"enabled": True, "method": "frappe.integrations.doctype.ldap_settings.ldap_settings.login"}


def frappes_own_context(context, **more):
	"""What `login.get_context` of the framework version 16 sets that the shell hands on, on a site with no social login and no LDAP."""
	context.update(
		app_name="Acme",
		logo="/files/acme-logo.png",
		login_label="Email / Username",
		login_with_email_link=1,
		disable_user_pass_login=1,
		disable_signup=1,
		**{"provider_logins": [], **more},
	)

	return context


def frappes_context_with_google_and_ldap(context):
	"""The framework's context on a site with an enabled Google Social Login Key and LDAP on."""
	return frappes_own_context(context, provider_logins=[GOOGLE], social_login=True, ldap_settings=LDAP)


def frappes_sanitize_redirect(redirect):
	"""`sanitize_redirect` of the framework version 16, on https://erp.example.com: it refuses only an address with another host."""
	if not redirect or not urlparse(redirect).netloc:
		return redirect

	return redirect if urlparse(redirect).netloc == "erp.example.com" else None


def shell(frappe, query=None, frappes=frappes_own_context):
	"""The shell's context for a request with `query`, on the site `frappe` stands in for."""
	context = SimpleNamespace(update=lambda **values: context.__dict__.update(values))
	frappe.local.request = SimpleNamespace(args=dict(query or {}))
	with (
		mock.patch.object(hub_sign_in, "frappe_login_context", side_effect=frappes),
		mock.patch.object(hub_sign_in, "sanitize_redirect", side_effect=frappes_sanitize_redirect),
	):
		hub_sign_in.get_context(context)

	return context


def test_the_company_page_gets_frappes_own_values_and_the_brand(on_site):
	frappe = on_site()
	assert shell(frappe).hub_sign_in_boot == {
		"app_name": "Acme",
		"logo": "/files/acme-logo.png",
		"login_label": "Email / Username",
		"login_with_email_link": True,
		"password_sign_in": False,
		"signup": False,
		"link_minutes": 10,
		"redirect_to": None,
		"link_expired": False,
		"two_factor": None,
		"ldap": None,
		"social_logins": [],
	}


def test_the_page_gets_the_social_logins_and_ldap_frappe_turned_on(on_site):
	frappe = on_site()
	boot = shell(frappe, frappes=frappes_context_with_google_and_ldap).hub_sign_in_boot
	assert (boot["social_logins"], boot["ldap"]) == ([GOOGLE], LDAP)


@pytest.mark.parametrize("method", ["OTP App", "SMS", "Email"])
def test_with_two_factor_on_the_page_gets_its_method(on_site, method):
	frappe = on_site(two_factor=1, two_factor_method=method)
	assert shell(frappe).hub_sign_in_boot["two_factor"] == {"method": method}


def test_the_page_names_the_link_lifetime_system_settings_gives(on_site):
	frappe = on_site(expiry=30)
	assert shell(frappe).hub_sign_in_boot["link_minutes"] == 30


def test_with_no_link_lifetime_set_the_page_says_frappes_10_minutes(on_site):
	frappe = on_site(expiry=None)
	assert shell(frappe).hub_sign_in_boot["link_minutes"] == 10


@pytest.mark.parametrize(
	"redirect", ["/desk/sales-order", "https://erp.example.com/desk/sales-order"], ids=["path", "same host"]
)
def test_a_redirect_on_this_site_is_handed_on(on_site, redirect):
	frappe = on_site()
	assert shell(frappe, {"redirect-to": redirect}).hub_sign_in_boot["redirect_to"] == redirect


@pytest.mark.parametrize(
	"redirect",
	[
		"javascript:fetch('/api/method/frappe.auth.get_logged_user')",
		"/\\evil.example",
		"//evil.example",
		"https://evil.example/desk",
		"https:/\\evil.example",
		"/\t/evil.example",
	],
	ids=["javascript", "slash-backslash", "double slash", "other host", "scheme backslash", "tab"],
)
def test_a_redirect_that_leaves_the_site_is_dropped(on_site, redirect):
	frappe = on_site()
	assert shell(frappe, {"redirect-to": redirect}).hub_sign_in_boot["redirect_to"] is None


def test_a_failed_email_link_lands_on_the_link_expired_state(on_site):
	frappe = on_site()
	assert shell(frappe, {"link": "expired"}).hub_sign_in_boot["link_expired"] is True


def test_a_signed_in_person_is_sent_on_by_frappes_own_rule(on_site):
	frappe = on_site()

	def signed_in(_context):
		raise Redirect

	with pytest.raises(Redirect):
		shell(frappe, frappes=signed_in)


def test_the_shell_loads_the_company_pages_script_and_style(on_site):
	frappe = on_site()
	assert shell(frappe).hub_sign_in_page == {
		"script": "/assets/acme_custom/sign_in/sign_in.js",
		"style": "/assets/acme_custom/sign_in/sign_in.css",
	}


def test_the_shell_at_its_own_address_is_not_found_when_frappes_login_is_shown(on_site):
	frappe = on_site(company_page={})
	with pytest.raises(PageDoesNotExist):
		shell(frappe)
