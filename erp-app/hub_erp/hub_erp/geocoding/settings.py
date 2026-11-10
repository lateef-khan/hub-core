# License: MIT
"""Frappe's Geolocation Settings, the page that already names the provider and its key for address autocomplete, with the
fields Hub ERP adds there (custom_fields.py)."""

import frappe
from frappe.utils import get_url

from hub_erp.geocoding import registry
from hub_erp.geocoding.geocoder import Geocoder
from hub_erp.geocoding.types.geocoder_settings import GeocoderSettings
from hub_erp.geocoding.types.geocoding_settings import GeocodingSettings

SETTINGS = "Geolocation Settings"
KM = "km"


def read_settings() -> GeocodingSettings:
	doc = frappe.get_cached_doc(SETTINGS)
	return GeocodingSettings(
		geocode_addresses=bool(doc.get("geocode_addresses")),
		provider=provider_name(doc),
		distance_unit=doc.get("distance_unit") or KM,
		geocoder=GeocoderSettings(
			api_key=doc.get_password("api_key", raise_exception=False) or "",
			base_url=doc.get("base_url") or "",
			lang=getattr(frappe.local, "lang", None) or "",
			user_agent=f"hub_erp geocoder (+{get_url()})",
		),
	)


def provider_name(doc) -> str:
	"""The geocoder's name: the Geocoding Provider, else Frappe's own Provider; blank when neither is set."""
	return doc.get("geocoding_provider") or doc.get("provider") or ""


def distance_unit() -> str:
	"""The unit the maps and the Contractor Explorer show distances in: "km" or "mi"."""
	return frappe.get_cached_doc(SETTINGS).get("distance_unit") or KM


def active_geocoder() -> tuple[str, Geocoder] | None:
	"""The provider's name and its geocoder, or None when Geolocation Settings names no provider."""
	read = read_settings()
	if not read.provider:
		return None

	return read.provider, registry.build_geocoder(read.provider, read.geocoder)
