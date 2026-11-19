# License: MIT
"""HERE's Geocoding and Search API v7: https://docs.here.com/geocoding-and-search/docs/code-geocode-address"""

from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.types.here_answer import HereAnswer
from hub_erp.geolocation.types.place import Place

URL = "https://geocode.search.hereapi.com/v1/geocode"


class Here(AddressService):
	attribution = "© HERE"
	attribution_url = "https://www.here.com/"
	needs_key = True

	def geocode(self, text: str) -> Place | None:
		params = {"q": text, "apiKey": self.settings.api_key, "limit": 1}
		if self.settings.lang:
			params["lang"] = self.settings.lang

		items = self.get_json(URL, params, shape=HereAnswer).items
		if not items:
			return None

		item = items[0]
		address = item.address
		street = " ".join(part for part in (address.houseNumber, address.street) if part)

		# HERE names the country with 3 letters (countryCode), so the cleaner finds it by its name.
		return Place(
			service="",
			id=item.id,
			label=item.title or address.label,
			line1=street,
			city=address.city,
			county=address.county,
			state=address.stateCode or address.state,
			postcode=address.postalCode,
			country=address.countryName,
			country_code="",
			lat=item.position.lat,
			lng=item.position.lng,
		)
