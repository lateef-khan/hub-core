# License: MIT
"""One tile setting for every map: Frappe's Map view, its form maps and Hub ERP's shared map all draw
`frappe.utils.map_defaults.tiles.default_tile`, and `public/js/map_tiles.bundle.js` sets it from what this module puts in
the page's boot. Blank values keep Frappe's own OpenStreetMap tiles.

The credit line also names the geocoder, because a provider can ask for it (Geoapify's free plan asks for
"Powered by Geoapify")."""

import frappe

from hub_erp.geocoding import registry
from hub_erp.geocoding.settings import SETTINGS, provider_name

BOOT_KEY = "hub_map_tiles"
# Frappe keeps each user's Desk boot in this cache hash (frappe/sessions.py).
DESK_BOOT_CACHE = "bootinfo"


def map_tiles() -> dict:
	doc = frappe.get_cached_doc(SETTINGS)
	provider = provider_name(doc)

	return {
		"url": (doc.get("tile_url") or "").strip(),
		"attribution": (doc.get("tile_attribution") or "").strip(),
		"geocoder_attribution": registry.attribution_of(provider) if provider else "",
	}


def extend_boot(bootinfo) -> None:
	"""`boot_session` hook: the Desk's boot."""
	bootinfo[BOOT_KEY] = map_tiles()


def update_website_context(context) -> None:
	"""`update_website_context` hook: the website's boot, which Frappe builds before it runs this hook."""
	context.boot[BOOT_KEY] = map_tiles()


def clear_boot(doc, method=None) -> None:
	"""A save of Geolocation Settings: each user's next Desk load builds the boot again, with the new tiles."""
	frappe.cache.delete_key(DESK_BOOT_CACHE)
