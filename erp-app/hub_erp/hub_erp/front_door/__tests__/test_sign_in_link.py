# License: MIT

import re
from pathlib import Path

import jinja2
import pytest

from hub_erp import hooks
from hub_erp.front_door.sign_in_link import short_sign_in_link

# What Frappe 16 mails: get_url(f"/api/method/frappe.www.login.login_via_key?key={key}").
KEY = "d41d8cd98f00b204e9800998ecf8427e"
FRAPPE_LINK = f"https://erp.example.com/api/method/frappe.www.login.login_via_key?key={KEY}"
SHORT_LINK = f"https://erp.example.com/signin?key={KEY}"
TEMPLATES = Path(hooks.__file__).parent / "templates" / "emails"


def _render_email(link: str | None) -> str:
	"""Renders the template as Frappe does: `_` and the `jinja` hook's methods are globals."""
	env = jinja2.Environment(loader=jinja2.FileSystemLoader(TEMPLATES))
	env.globals.update(_=lambda text: text, short_sign_in_link=short_sign_in_link)
	return env.get_template("login_with_email_link.html").render(link=link, minutes=10, app_name="Acme ERP")


def _redirect_for(path: str, query: str) -> str:
	"""Frappe 16's `resolve_redirect` (frappe/website/path_resolver.py), for the first matching hook rule."""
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
