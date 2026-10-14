# License: MIT
"""The redirect rules come from the Desk's glue (desk-image/initializers/hub_glue.rb) and the Hub's
sign-in page: a signed-out GET of the sign-in page goes to the Hub with `?app=erp`; `?local=1` keeps
the site's own form; an unset or non-absolute setting changes nothing.
"""

import pytest

from hub_sign_in.hub_login import goes_to_hub, hub_login_location


@pytest.mark.parametrize(
	("value", "expected"),
	[
		("https://hub.example.com/chat/login.html", "https://hub.example.com/chat/login.html?app=erp"),
		(" http://hub.example.localhost:5299/chat/login.html ", "http://hub.example.localhost:5299/chat/login.html?app=erp"),
		("https://hub.example.com/chat/login.html?app=desk", "https://hub.example.com/chat/login.html?app=erp"),
		("https://hub.example.com/chat/login.html?app=erp", "https://hub.example.com/chat/login.html?app=erp"),
		("https://hub.example.com/login?theme=dark", "https://hub.example.com/login?theme=dark&app=erp"),
		("https://hub.example.com", "https://hub.example.com/?app=erp"),
		("https://hub.example.com/login#top", "https://hub.example.com/login?app=erp"),
	],
)
def test_the_hub_sign_in_page_is_named_with_app_erp(value, expected):
	assert hub_login_location(value) == expected


@pytest.mark.parametrize(
	"value",
	[None, "", "/chat/login.html", "hub.example.com/login", "javascript:alert(1)", "ftp://hub.example.com/login", "https://user:pw@hub.example.com/login", "https://hub.example.com:abc/login", "https:///login", 42],
)
def test_anything_but_an_absolute_http_url_sends_nobody_to_the_hub(value):
	assert hub_login_location(value) is None


@pytest.mark.parametrize("path", ["/login", "/login/", "//login", "///login//"])
def test_a_signed_out_get_of_the_sign_in_page_goes_to_the_hub(path):
	assert goes_to_hub("GET", path, "Guest", None)


@pytest.mark.parametrize(
	("method", "path", "user", "local"),
	[
		("GET", "/login", "Guest", "1"),
		("GET", "/login", "ann@example.com", None),
		("GET", "/login", "Administrator", None),
		("POST", "/login", "Guest", None),
		("HEAD", "/login", "Guest", None),
		("GET", "/desk", "Guest", None),
		("GET", "/login-help", "Guest", None),
		("GET", "/api/method/login", "Guest", None),
		("GET", "/", "Guest", None),
	],
)
def test_anything_else_stays_on_the_site(method, path, user, local):
	assert not goes_to_hub(method, path, user, local)
