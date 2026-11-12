# License: MIT
"""Geoapify's Address Autocomplete and forward geocoding, which give one result shape:
https://apidocs.geoapify.com/docs/geocoding/address-autocomplete/ and
https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/"""

from hub_erp.geolocation.service import SUGGESTIONS, AddressService
from hub_erp.geolocation.types.place import Place

AUTOCOMPLETE_URL = "https://api.geoapify.com/v1/geocode/autocomplete"
SEARCH_URL = "https://api.geoapify.com/v1/geocode/search"


class Geoapify(AddressService):
	# The free plan's terms ask for this credit, and for OpenStreetMap's (its data).
	attribution = "Powered by Geoapify"
	attribution_url = "https://www.geoapify.com/"
	osm_data = True
	needs_key = True

	def suggest(self, text: str) -> list[Place]:
		answer = self.get_json(AUTOCOMPLETE_URL, self.params(text, SUGGESTIONS), timeout=self.suggest_timeout)

		return [place_of(result) for result in (answer or {}).get("results") or []]

	def geocode(self, text: str) -> Place | None:
		results = (self.get_json(SEARCH_URL, self.params(text, 1)) or {}).get("results") or []

		return place_of(results[0]) if results else None

	def params(self, text: str, limit: int) -> dict:
		params = {"text": text, "apiKey": self.settings.api_key, "limit": limit, "format": "json"}
		if self.settings.lang:
			params["lang"] = self.settings.lang

		return params


def place_of(result: dict) -> Place:
	street = " ".join(part for part in (result.get("housenumber"), result.get("street")) if part)

	return Place(
		service="",
		id=str(result.get("place_id") or ""),
		label=result.get("formatted") or "",
		line1=street,
		city=result.get("city") or "",
		county=result.get("county") or "",
		state=result.get("state_code") or result.get("state") or "",
		postcode=result.get("postcode") or "",
		country=result.get("country") or "",
		country_code=(result.get("country_code") or "").upper(),
		lat=float(result["lat"]) if result.get("lat") is not None else None,
		lng=float(result["lon"]) if result.get("lon") is not None else None,
	)
