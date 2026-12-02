# License: MIT

import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp import hooks
from hub_erp.front_door import sign_in_link
from hub_erp.front_door.sign_in_link import short_sign_in_link

# What the framework version 16 mails: get_url(f"/api/method/frappe.www.login.login_via_key?key={key}").
KEY = "d41d8cd98f00b204e9800998ecf8427e"
FRAPPE_LINK = f"https://erp.example.com/api/method/frappe.www.login.login_via_key?key={KEY}"
SHORT_LINK = f"https://erp.example.com/signin?key={KEY}"
TEMPLATES = Path(hooks.__file__).parent / "templates" / "emails"


def _render_email(link: str | None) -> str:
	"""Renders the template as the framework does: `_` and the `jinja` hook's methods are globals."""
	env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES))
	env.globals.update(_=lambda text: text, short_sign_in_link=short_sign_in_link)
	return env.get_template("login_with_email_link.html").render(link=link, minutes=10, app_name="Acme ERP")


def _redirect_for(path: str, query: str) -> str:
	"""`resolve_redirect` of the framework version 16 (frappe/website/path_resolver.py), for the first matching hook rule."""
	for rule in hooks.website_redirects:
		pattern = rule["source"].strip("/ ") + "$"
		if re.match(pattern, path):
			location = re.sub(pattern, rule["target"], path)
			if rule["forward_query_parameters"] and query:
				location += ("&" if "?" in location else "?") + query
			return location
	raise AssertionError(f"no redirect for {path}")


def test_the_link_is_the_short_address_on_the_same_site():
	assert short_sign_in_link(FRAPPE_LINK) == SHORT_LINK


def test_the_scheme_and_host_of_the_link_are_kept():
	assert short_sign_in_link(FRAPPE_LINK.replace("https://erp.example.com", "http://localhost:8000")) == (
		f"http://localhost:8000/signin?key={KEY}"
	)


@pytest.mark.parametrize(
	"link",
	[
		None,
		"",
		"https://erp.example.com/api/method/frappe.www.login.login_via_key",
		f"https://erp.example.com/api/method/other?key={KEY}&key=second",
	],
)
def test_a_link_without_a_single_key_is_left_as_it_is(link):
	assert short_sign_in_link(link) == link


def test_the_email_carries_the_short_link_and_no_trace_of_frappe():
	body = _render_email(FRAPPE_LINK)
	assert body.count(SHORT_LINK) == 3
	assert "frappe" not in body.lower()
	assert "/api/method/" not in body


def test_the_email_without_a_link_still_renders():
	assert 'href="#"' in _render_email(None)


def test_the_short_link_goes_to_frappes_own_sign_in_with_its_key():
	assert _redirect_for("signin", f"key={KEY}") == f"/api/method/frappe.www.login.login_via_key?key={KEY}"


def test_the_redirect_is_not_kept_by_browsers():
	assert hooks.website_redirects[0]["redirect_http_status"] == 302


# After a good key, `redirect_post_login` of the framework version 16 sends every desk user to the first app's route.
SETUP_HOME = "https://erp.example.com/desk/home"


# What `login_via_key` of the framework version 16 answers a bad or expired key with: its plain message page.
NOT_PERMITTED_PAGE = {"type": "page", "route": "message", "http_status_code": 403}


def _sign_in(
	user_type="System User", role_home_pages=("desk/service-desk",), key_ok=True, company_page=False
):
	"""Runs `login_via_key` on a stand-in for the framework and returns where it sends the person."""
	response = {}

	def frappes_own(key):
		if key_ok:
			response.update(type="redirect", location=SETUP_HOME)
		else:
			response.update(NOT_PERMITTED_PAGE)

	with (
		mock.patch.object(sign_in_link, "frappe") as frappe,
		mock.patch.object(sign_in_link, "frappe_login_via_key", side_effect=frappes_own),
		mock.patch.object(sign_in_link, "get_url", side_effect=lambda path: f"https://erp.example.com{path}"),
		mock.patch.object(sign_in_link, "get_home_page", return_value="desk/service-desk"),
		mock.patch.object(sign_in_link, "draws_sign_in", return_value=company_page),
	):
		frappe.local.response = response
		frappe.session = SimpleNamespace(user="rep@example.com" if key_ok else "Guest")
		frappe.db.get_value.return_value = user_type
		frappe.get_all.return_value = [{"name": "Support Team"}] if role_home_pages else []
		sign_in_link.login_via_key(KEY)
	return response.get("location")


def test_the_email_link_takes_a_desk_user_to_their_roles_home_page():
	assert _sign_in() == "https://erp.example.com/desk/service-desk"


def test_a_desk_user_whose_roles_have_no_home_page_goes_where_frappe_sends_them():
	assert _sign_in(role_home_pages=()) == SETUP_HOME


def test_a_customer_goes_where_frappe_sends_them():
	assert _sign_in(user_type="Website User") == SETUP_HOME


def test_a_bad_key_signs_no_one_in_and_sends_no_one_anywhere():
	assert _sign_in(key_ok=False) is None


def test_a_bad_or_expired_key_lands_on_the_company_pages_link_expired_state():
	assert _sign_in(key_ok=False, company_page=True) == "https://erp.example.com/login?link=expired"
