# License: MIT
"""Geoapify's Address Autocomplete and forward geocoding, which give one result shape:
https://apidocs.geoapify.com/docs/geocoding/address-autocomplete/ and
https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/"""

from hub_erp.geolocation.service import SUGGESTIONS, AddressService
from hub_erp.geolocation.types.geoapify_answer import GeoapifyAnswer
from hub_erp.geolocation.types.geoapify_result import GeoapifyResult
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
		answer = self.get_json(
			AUTOCOMPLETE_URL,
			self.params(text, SUGGESTIONS),
			timeout=self.suggest_timeout,
			shape=GeoapifyAnswer,
		)

		return [place_of(result) for result in answer.results]

	def geocode(self, text: str) -> Place | None:
		results = self.get_json(SEARCH_URL, self.params(text, 1), shape=GeoapifyAnswer).results

		return place_of(results[0]) if results else None

	def params(self, text: str, limit: int) -> dict:
		params = {"text": text, "apiKey": self.settings.api_key, "limit": limit, "format": "json"}
		if self.settings.lang:
			params["lang"] = self.settings.lang

		return params


def place_of(result: GeoapifyResult) -> Place:
	street = " ".join(part for part in (result.housenumber, result.street) if part)

	return Place(
		service="",
		id=result.place_id,
		label=result.formatted,
		line1=street,
		city=result.city,
		county=result.county,
		state=result.state_code or result.state,
		postcode=result.postcode,
		country=result.country,
		country_code=result.country_code.upper(),
		lat=result.lat,
		lng=result.lon,
	)
