# License: MIT
"""One tile setting for every map: the framework's Map view, its form maps and Hub ERP's shared map all draw
`frappe.utils.map_defaults.tiles.default_tile`, and `public/js/map_tiles.bundle.js` sets it from what this module puts in
the page's boot. Blank values keep the framework's own OpenStreetMap tiles.

The credit line also names each address service of Geolocation Settings, because a service can ask for it (Geoapify's free
plan asks for "Powered by Geoapify", LocationIQ's for "Search by LocationIQ.com"), and any of them may have placed a point
on the map. A service whose row has "Show Service Credit" off is not named."""

import frappe

from hub_erp.geolocation import registry
from hub_erp.geolocation.settings import SETTINGS, hidden_credits, service_names

BOOT_KEY = "hub_map_tiles"
# The framework keeps each user's Desk boot in this cache hash (frappe/sessions.py).
DESK_BOOT_CACHE = "bootinfo"


def map_tiles() -> dict:
	doc = frappe.get_cached_doc(SETTINGS)
	hidden = hidden_credits(doc)
	service_credits = [registry.attribution_of(name)[0] for name in service_names() if name not in hidden]

	return {
		"url": (doc.get("tile_url") or "").strip(),
		"attribution": (doc.get("tile_attribution") or "").strip(),
		"geocoder_attribution": " · ".join(dict.fromkeys(credit for credit in service_credits if credit)),
	}


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook: the Desk's boot."""
	bootinfo[BOOT_KEY] = map_tiles()


def update_website_context(context) -> None:
	"""`update_website_context` hook: the website's boot, which the framework builds before it runs this hook."""
	context.boot[BOOT_KEY] = map_tiles()


def clear_boot(doc, method=None) -> None:
	"""A save of Geolocation Settings: each user's next Desk load builds the boot again, with the new tiles."""
	frappe.cache.delete_key(DESK_BOOT_CACHE)
