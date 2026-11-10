# License: MIT

from unittest import mock

import pytest

from hub_erp.service import chatwoot_tab as module


def boot_with(desk_url):
	bootinfo = {}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.conf = {} if desk_url is None else {"desk_url": desk_url}
		module.extend_boot(bootinfo)
	return bootinfo


# An origin is what a browser puts in `event.origin`: the scheme, the host, and the port when it is not the scheme's own.
@pytest.mark.parametrize(
	("desk_url", "origin"),
	[
		("https://desk.example.com", "https://desk.example.com"),
		(" https://desk.example.com/ ", "https://desk.example.com"),
		("https://desk.example.com/app/inbox?x=1", "https://desk.example.com"),
		("http://localhost:3000/", "http://localhost:3000"),
	],
)
def test_the_boot_holds_the_origin_of_the_desk_address(desk_url, origin):
	assert boot_with(desk_url) == {"hub_desk_origin": origin}


@pytest.mark.parametrize("desk_url", [None, "", "  ", "desk.example.com", "/hub", "ftp://desk.example.com"])
def test_the_boot_has_no_key_while_the_site_has_no_usable_desk_address(desk_url):
	assert boot_with(desk_url) == {}
