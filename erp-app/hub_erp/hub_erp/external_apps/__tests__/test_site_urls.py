# License: MIT

from hub_erp.external_apps.site_urls import read_site_urls, resolve_url, sign_out_urls
from hub_erp.external_apps.types.site_urls import SiteUrls

BOTH = SiteUrls(hub_url="https://chat.example.com", desk_url="https://desk.example.com")
NO_DESK = SiteUrls(hub_url="https://chat.example.com", desk_url="")
NEITHER = SiteUrls(hub_url="", desk_url="")


def test_the_site_config_addresses_are_trimmed_and_lose_a_trailing_slash():
	conf = {"hub_url": " https://chat.example.com/ ", "desk_url": "https://desk.example.com"}
	assert read_site_urls(conf) == BOTH


def test_an_address_the_site_config_does_not_have_is_empty():
	assert read_site_urls({"hub_url": None}) == NEITHER


def test_a_placeholder_is_filled_in_from_the_site_config():
	url = "{hub_url}/signin?returnUrl=/chat/"
	assert resolve_url(url, BOTH) == "https://chat.example.com/signin?returnUrl=/chat/"


def test_a_url_with_no_placeholder_is_left_as_it_is():
	assert resolve_url("https://example.com/app", NEITHER) == "https://example.com/app"


def test_a_url_whose_placeholder_has_no_value_resolves_to_none():
	assert resolve_url("{desk_url}/x", NO_DESK) is None
	assert resolve_url("{hub_url}/x", NEITHER) is None


def test_sign_out_loads_the_hub_and_desk_pages_in_that_order():
	assert sign_out_urls(BOTH) == [
		"https://chat.example.com/desk/sign-out-chat",
		"https://desk.example.com/hub/sign-out",
	]


def test_sign_out_skips_desk_while_desk_url_is_not_set():
	assert sign_out_urls(NO_DESK) == ["https://chat.example.com/desk/sign-out-chat"]


def test_sign_out_loads_nothing_while_hub_url_is_not_set():
	assert sign_out_urls(SiteUrls(hub_url="", desk_url="https://desk.example.com")) == []
