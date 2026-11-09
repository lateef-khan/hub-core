# License: MIT
"""Geoapify's forward geocoding: https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/"""

from hub_erp.geocoding.geocoder import Geocoder
from hub_erp.geocoding.types.point import Point

URL = "https://api.geoapify.com/v1/geocode/search"


class Geoapify(Geocoder):
	# The free plan's terms ask for this credit.
	attribution = "Powered by Geoapify"

	def geocode(self, text: str) -> Point | None:
		params = {"text": text, "apiKey": self.settings.api_key, "limit": 1, "format": "json"}
		if self.settings.lang:
			params["lang"] = self.settings.lang

		results = self.get_json(URL, params).get("results") or []
		if not results:
			return None

		return Point(float(results[0]["lat"]), float(results[0]["lon"]))
