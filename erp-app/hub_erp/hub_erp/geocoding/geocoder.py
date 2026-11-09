# License: MIT
"""What a geocoder is: it turns the text of an address into a point. Hub ERP ships one for each provider Frappe's
Geolocation Settings offers (providers/); another app adds its own by listing its class under `hub_erp_geocoders` in its
hooks.py (registry.py), with no change here."""

from abc import ABC, abstractmethod

import requests

from hub_erp.geocoding.types.geocoder_settings import GeocoderSettings
from hub_erp.geocoding.types.geocoding_error import GeocodingError
from hub_erp.geocoding.types.point import Point

TIMEOUT_SECONDS = 15


class Geocoder(ABC):
	# The credit the provider's terms ask for, shown in the map's credit line.
	attribution = ""

	def __init__(self, settings: GeocoderSettings):
		self.settings = settings

	@abstractmethod
	def geocode(self, text: str) -> Point | None:
		"""The point of the best match for `text`, or None when the provider finds no match. Raises `GeocodingError`
		when the provider does not answer."""

	def get_json(self, url: str, params: dict, headers: dict | None = None):
		"""The JSON answer of a GET. A failed call is a `GeocodingError`, so the caller tries again later."""
		try:
			response = requests.get(url, params=params, headers=headers or {}, timeout=TIMEOUT_SECONDS)
			response.raise_for_status()

			return response.json()
		except Exception as error:
			raise GeocodingError(f"{type(self).__name__} did not answer: {error}") from error
