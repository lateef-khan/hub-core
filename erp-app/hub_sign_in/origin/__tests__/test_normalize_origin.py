# License: MIT

import pytest

from hub_sign_in.origin.normalize_origin import normalize_origin


@pytest.mark.parametrize(
	("value", "expected"),
	[
		("https://hub.example.com", "https://hub.example.com"),
		("https://hub.example.com/", "https://hub.example.com"),
		(" http://hub.example.localhost:5299 ", "http://hub.example.localhost:5299"),
	],
)
def test_an_origin_is_kept_as_scheme_host_and_port(value, expected):
	assert normalize_origin(value) == expected


@pytest.mark.parametrize(
	"value",
	[
		None,
		"",
		"*",
		"hub.example.com",
		"ftp://hub.example.com",
		"https://hub.example.com/path",
		"https://hub.example.com?x=1",
		"https://user:pw@hub.example.com",
		"https://hub.example.com:abc",
		42,
	],
)
def test_anything_else_is_not_an_origin(value):
	assert normalize_origin(value) is None
