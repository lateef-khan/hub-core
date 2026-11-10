# License: MIT
"""A Nominatim server's search: https://nominatim.org/release-docs/latest/api/Search/

Meant for a self-hosted server. The public one allows at most one call a second and no bulk geocoding, and it refuses a
call without a User-Agent that names the caller (Python's default is refused with 403)."""

from hub_erp.geocoding.geocoder import Geocoder
from hub_erp.geocoding.types.point import Point


class Nominatim(Geocoder):
	attribution = "© OpenStreetMap contributors"

	def geocode(self, text: str) -> Point | None:
		params = {"q": text, "format": "jsonv2", "limit": 1}
		if self.settings.lang:
			params["accept-language"] = self.settings.lang

		url = f"{self.settings.base_url.rstrip('/')}/search"
		places = self.get_json(url, params, headers={"User-Agent": self.settings.user_agent})
		if not places:
			return None

		return Point(float(places[0]["lat"]), float(places[0]["lon"]))
