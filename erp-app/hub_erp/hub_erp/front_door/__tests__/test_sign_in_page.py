# License: MIT
"""The seams of the company sign-in page: the page renderer that answers for `/login` (`CompanySignInPage`), and the
context of the page that holds the company's page (`www/hub_sign_in.py`).

What Frappe 16's own `/login` does is from `frappe/www/login.py`: `get_context` sends a signed-in person on with
`frappe.Redirect`, and `send_login_link` uses 10 minutes when System Settings has no link lifetime."""

from contextlib import ExitStack
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.branding import theme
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


def a_site(
	company_page=COMPANY_PAGE, two_factor=0, ldap=0, social_logins=(), expiry=10, brand_color="#015BB5"
):
	"""A stand-in Frappe for a site with these settings. The hook is gathered as Frappe gathers a dict key."""
	frappe = mock.MagicMock()
	frappe.get_hooks.side_effect = lambda key: company_page if key == "hub_erp_sign_in_page" else []
	system_settings = {"enable_two_factor_auth": two_factor, "login_with_email_link_expiry": expiry}
	frappe.get_system_settings.side_effect = system_settings.get
	frappe.db.get_single_value.side_effect = lambda doctype, field: (
		ldap if doctype == "LDAP Settings" else None
	)
	frappe.get_all.side_effect = lambda doctype, **_: (
		list(social_logins) if doctype == "Social Login Key" else []
	)
	frappe.get_website_settings.side_effect = lambda field: (
		brand_color if field == "hub_brand_color" else None
	)
	frappe.PageDoesNotExistError = PageDoesNotExist

	return frappe


@pytest.fixture
def on_site():
	"""`on_site(**settings)` runs the rest of the test on a site with those settings."""
	with ExitStack() as stack:

		def use(**settings):
			frappe = a_site(**settings)
			for module in (company_hooks, sign_in_page, theme, hub_sign_in):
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


@pytest.mark.parametrize(
	"settings",
	[{"two_factor": 1}, {"ldap": 1}, {"social_logins": [{"name": "google"}]}],
	ids=["two-factor", "LDAP", "social login"],
)
def test_a_site_that_signs_in_a_way_the_company_page_does_not_draw_keeps_frappes_own(on_site, settings):
	on_site(**settings)
	assert renders_login() is False


def test_the_page_is_drawn_as_the_login_address(on_site):
	on_site()
	assert sign_in_page.CompanySignInPage("login").render() == "rendered login as 200"


# The context of the shell, www/hub_sign_in.py.


def frappes_own_context(context):
	"""What Frappe 16's `login.get_context` sets that the shell hands on."""
	context.update(
		app_name="Acme",
		logo="/files/acme-logo.png",
		login_label="Email / Username",
		login_with_email_link=1,
		disable_user_pass_login=1,
		disable_signup=1,
	)

	return context


def shell(frappe, query=None, frappes=frappes_own_context):
	"""The shell's context for a request with `query`, on the site `frappe` stands in for."""
	context = SimpleNamespace(update=lambda **values: context.__dict__.update(values))
	frappe.local.request = SimpleNamespace(args=dict(query or {}))
	with (
		mock.patch.object(hub_sign_in, "frappe_login_context", side_effect=frappes),
		mock.patch.object(
			hub_sign_in,
			"sanitize_redirect",
			side_effect=lambda path: path and f"https://erp.example.com{path}",
		),
	):
		hub_sign_in.get_context(context)

	return context


def test_the_company_page_gets_frappes_own_values_and_the_brand(on_site):
	frappe = on_site()
	assert shell(frappe).hub_sign_in_boot == {
		"app_name": "Acme",
		"logo": "/files/acme-logo.png",
		"brand_color": "#015BB5",
		"login_label": "Email / Username",
		"login_with_email_link": True,
		"password_sign_in": False,
		"signup": False,
		"link_minutes": 10,
		"redirect_to": None,
		"link_expired": False,
	}


def test_the_page_names_the_link_lifetime_system_settings_gives(on_site):
	frappe = on_site(expiry=30)
	assert shell(frappe).hub_sign_in_boot["link_minutes"] == 30


def test_with_no_link_lifetime_set_the_page_says_frappes_10_minutes(on_site):
	frappe = on_site(expiry=None)
	assert shell(frappe).hub_sign_in_boot["link_minutes"] == 10


def test_redirect_to_is_handed_on_as_frappe_makes_it_safe(on_site):
	frappe = on_site()
	boot = shell(frappe, {"redirect-to": "/desk/sales-order"}).hub_sign_in_boot
	assert boot["redirect_to"] == "https://erp.example.com/desk/sales-order"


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
