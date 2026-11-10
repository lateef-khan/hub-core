# License: MIT
"""HERE's Geocoding and Search API v7: https://docs.here.com/geocoding-and-search/docs/code-geocode-address"""

from hub_erp.geocoding.geocoder import Geocoder
from hub_erp.geocoding.types.point import Point

URL = "https://geocode.search.hereapi.com/v1/geocode"


class Here(Geocoder):
	attribution = "© HERE"

	def geocode(self, text: str) -> Point | None:
		params = {"q": text, "apiKey": self.settings.api_key, "limit": 1}
		if self.settings.lang:
			params["lang"] = self.settings.lang

		items = self.get_json(URL, params).get("items") or []
		if not items:
			return None

		position = items[0]["position"]
		return Point(float(position["lat"]), float(position["lng"]))
