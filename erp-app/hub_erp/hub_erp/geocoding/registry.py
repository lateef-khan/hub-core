# License: MIT
"""The geocoders an installed app lists in its hooks.py, so Hub ERP knows none of them by name:

	hub_erp_geocoders = {"Geoapify": "hub_erp.geocoding.providers.geoapify.Geoapify"}

The names are those of Frappe's Geolocation Settings Provider list, so a site that picked a provider for address
autocomplete geocodes with the same one. A geocoder is a `Geocoder` subclass built with `GeocoderSettings`.
"""

import frappe
from frappe import _

from hub_erp.geocoding.geocoder import Geocoder
from hub_erp.geocoding.types.geocoder_settings import GeocoderSettings
from hub_erp.geocoding.types.geocoding_error import GeocodingError

HOOK = "hub_erp_geocoders"


def geocoder_names() -> list[str]:
	"""The names the Geocoding Provider list offers."""
	return sorted(frappe.get_hooks(HOOK))


def attribution_of(name: str) -> str:
	"""The credit line the geocoder listed under `name` asks for on a map; blank for a name no app lists."""
	paths = frappe.get_hooks(HOOK).get(name)
	return frappe.get_attr(paths[-1]).attribution if paths else ""


def build_geocoder(name: str, settings: GeocoderSettings) -> Geocoder:
	"""The geocoder listed under `name`, built with `settings`."""
	paths = frappe.get_hooks(HOOK).get(name)
	if not paths:
		raise GeocodingError(_("{0} is not a geocoder an installed app lists.").format(name))

	# An app that lists a name another app also lists comes later, and the last one wins, as Frappe's hooks do.
	return frappe.get_attr(paths[-1])(settings)
