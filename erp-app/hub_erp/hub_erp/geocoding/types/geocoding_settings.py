# License: MIT

from dataclasses import dataclass

from hub_erp.geocoding.types.geocoder_settings import GeocoderSettings


@dataclass(frozen=True)
class GeocodingSettings:
	"""Frappe's Geolocation Settings with Hub ERP's fields, read as plain values."""

	geocode_addresses: bool
	# The name of the geocoder: Geocoding Provider, or Frappe's own Provider when that is blank.
	provider: str
	# "km" or "mi".
	distance_unit: str
	geocoder: GeocoderSettings
