# License: MIT

import pytest

from hub_sign_in.signed_out_redirect.hub_login_location import hub_login_location


@pytest.mark.parametrize(
	("value", "app", "expected"),
	[
		("https://hub.example.com/chat/login.html", "erp", "https://hub.example.com/chat/login.html?app=erp"),
		("https://hub.example.com/chat/login.html", "crm", "https://hub.example.com/chat/login.html?app=crm"),
		(
			" http://hub.example.localhost:5299/chat/login.html ",
			"crm",
			"http://hub.example.localhost:5299/chat/login.html?app=crm",
		),
		(
			"https://hub.example.com/chat/login.html?app=desk",
			"crm",
			"https://hub.example.com/chat/login.html?app=crm",
		),
		(
			"https://hub.example.com/chat/login.html?app=erp",
			"erp",
			"https://hub.example.com/chat/login.html?app=erp",
		),
		(
			"https://hub.example.com/login?theme=dark",
			"crm",
			"https://hub.example.com/login?theme=dark&app=crm",
		),
		("https://hub.example.com", "erp", "https://hub.example.com/?app=erp"),
		("https://hub.example.com/login#top", "erp", "https://hub.example.com/login?app=erp"),
	],
)
def test_the_hub_sign_in_page_is_named_with_the_asking_app(value, app, expected):
	assert hub_login_location(value, app) == expected


@pytest.mark.parametrize(
	"value",
	[
		None,
		"",
		"/chat/login.html",
		"hub.example.com/login",
		"javascript:alert(1)",
		"ftp://hub.example.com/login",
		"https://user:pw@hub.example.com/login",
		"https://hub.example.com:abc/login",
		"https:///login",
		42,
	],
)
def test_anything_but_an_absolute_http_url_sends_nobody_to_the_hub(value):
	assert hub_login_location(value, "erp") is None
