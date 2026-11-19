# License: MIT
"""LocationIQ, a second OpenStreetMap service: https://docs.locationiq.com/reference/autocomplete-2,
https://docs.locationiq.com/reference/search and https://docs.locationiq.com/reference/lookup-1

Its terms let a site keep the answers ("You can store response data forever", https://locationiq.com/tos), so a point it
gives is stored on the Address like any other. The free plan asks for a link back, "Search by LocationIQ.com"
(https://locationiq.com/pricing), and its data is OpenStreetMap's (https://locationiq.com/attribution)."""

from hub_erp.geolocation.service import SUGGESTIONS, AddressService
from hub_erp.geolocation.types.locationiq_place import LocationIQPlace
from hub_erp.geolocation.types.locationiq_places import LocationIQPlaces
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
		places = self.get_json(
			f"{URL}/autocomplete", params, timeout=self.suggest_timeout, shape=LocationIQPlaces
		)

		return [place_of(place) for place in places or []]

	def pick(self, id: str) -> Place | None:
		if not id:
			return None

		params = {**self.params(), "osm_ids": id, "addressdetails": 1}
		places = self.get_json(f"{URL}/lookup", params, timeout=self.suggest_timeout, shape=LocationIQPlaces)

		return place_of(places[0]) if places else None

	def geocode(self, text: str) -> Place | None:
		params = {**self.params(), "q": text, "limit": 1, "addressdetails": 1}
		places = self.get_json(f"{URL}/search", params, shape=LocationIQPlaces)

		return place_of(places[0]) if places else None

	def params(self) -> dict:
		# `normalizecity` puts a town or a village in `city`; `statecode` adds the state's code.
		params = {"key": self.settings.api_key, "format": "json", "normalizecity": 1, "statecode": 1}
		if self.settings.lang:
			params["accept-language"] = self.settings.lang

		return params

	def no_match(self, response) -> bool:
		# "Unable to geocode": no place matches the text (https://docs.locationiq.com/docs/errors).
		return response.status_code == NOT_FOUND


def place_of(place: LocationIQPlace) -> Place:
	address = place.address
	street = " ".join(part for part in (address.house_number, address.road) if part)
	osm_type = OSM_TYPES.get(place.osm_type, "")

	return Place(
		service="",
		id=f"{osm_type}{place.osm_id}" if osm_type and place.osm_id else "",
		label=place.display_name,
		line1=street,
		city=address.city or address.town or address.village,
		county=address.county,
		state=address.state_code or address.state,
		postcode=address.postcode,
		country=address.country,
		country_code=address.country_code.upper(),
		lat=place.lat,
		lng=place.lon,
	)
