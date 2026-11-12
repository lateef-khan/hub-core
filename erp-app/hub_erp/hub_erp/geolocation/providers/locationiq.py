# License: MIT
"""LocationIQ, a second OpenStreetMap service: https://docs.locationiq.com/reference/autocomplete-2,
https://docs.locationiq.com/reference/search and https://docs.locationiq.com/reference/lookup-1

Its terms let a site keep the answers ("You can store response data forever", https://locationiq.com/tos), so a point it
gives is stored on the Address like any other. The free plan asks for a link back, "Search by LocationIQ.com"
(https://locationiq.com/pricing), and its data is OpenStreetMap's (https://locationiq.com/attribution)."""

from hub_erp.geolocation.service import SUGGESTIONS, AddressService
from hub_erp.geolocation.types.place import Place

URL = "https://api.locationiq.com/v1"
NOT_FOUND = 404
# Its lookup takes an OSM id with the type's first letter: N(ode), W(ay) or R(elation).
OSM_TYPES = {"node": "N", "way": "W", "relation": "R"}


class LocationIQ(AddressService):
	attribution = "Search by LocationIQ.com"
	attribution_url = "https://locationiq.com/"
	osm_data = True
	needs_key = True

	def suggest(self, text: str) -> list[Place]:
		params = {**self.params(), "q": text, "limit": SUGGESTIONS, "dedupe": 1}
		answer = self.get_json(f"{URL}/autocomplete", params, timeout=self.suggest_timeout)

		return [place_of(result) for result in as_list(answer)]

	def pick(self, id: str) -> Place | None:
		if not id:
			return None

		params = {**self.params(), "osm_ids": id, "addressdetails": 1}
		results = as_list(self.get_json(f"{URL}/lookup", params, timeout=self.suggest_timeout))

		return place_of(results[0]) if results else None

	def geocode(self, text: str) -> Place | None:
		params = {**self.params(), "q": text, "limit": 1, "addressdetails": 1}
		results = as_list(self.get_json(f"{URL}/search", params))

		return place_of(results[0]) if results else None

	def params(self) -> dict:
		# `normalizecity` puts a town or a village in `city`; `statecode` adds the state's code.
		params = {"key": self.settings.api_key, "format": "json", "normalizecity": 1, "statecode": 1}
		if self.settings.lang:
			params["accept-language"] = self.settings.lang

		return params

	def no_match(self, response) -> bool:
		# "Unable to geocode": no place matches the text (https://docs.locationiq.com/docs/errors).
		return response.status_code == NOT_FOUND


def as_list(answer) -> list[dict]:
	"""The places of an answer: a list, or one place on its own as the docs' examples of autocomplete and lookup show."""
	if isinstance(answer, dict):
		return [answer]

	return answer or []


def place_of(result: dict) -> Place:
	address = result.get("address") or {}
	street = " ".join(part for part in (address.get("house_number"), address.get("road")) if part)
	osm_type = OSM_TYPES.get(result.get("osm_type") or "", "")

	return Place(
		service="",
		id=f"{osm_type}{result['osm_id']}" if osm_type and result.get("osm_id") else "",
		label=result.get("display_name") or "",
		line1=street,
		city=address.get("city") or address.get("town") or address.get("village") or "",
		county=address.get("county") or "",
		state=address.get("state_code") or address.get("state") or "",
		postcode=address.get("postcode") or "",
		country=address.get("country") or "",
		country_code=(address.get("country_code") or "").upper(),
		lat=float(result["lat"]) if result.get("lat") is not None else None,
		lng=float(result["lon"]) if result.get("lon") is not None else None,
	)
