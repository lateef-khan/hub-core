# License: MIT
"""The page's boot for the Customer list inside a Chatwoot Dashboard App tab (public/js/customer_list.js).

The list takes the contact's number from Chatwoot only when the message comes from Chatwoot's own origin, so the page needs
that origin. It is the origin of the site config `desk_url`, which the front door setup already writes (front_door/setup.py).
A site with no usable `desk_url` gets no key, and the list then never listens.
"""

from urllib.parse import urlsplit

import frappe

from hub_erp.external_apps.site_urls import read_site_urls

BOOT_KEY = "hub_desk_origin"


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: `hub_desk_origin`, the origin of the Desk address."""
	origin = origin_of(read_site_urls(frappe.conf).desk_url)
	if origin:
		bootinfo[BOOT_KEY] = origin


def origin_of(url: str) -> str | None:
	"""The scheme and host (and port) of `url`, or None when it is no http or https address."""
	parts = urlsplit(url)
	if parts.scheme not in ("http", "https") or not parts.netloc:
		return None

	return f"{parts.scheme}://{parts.netloc}"
