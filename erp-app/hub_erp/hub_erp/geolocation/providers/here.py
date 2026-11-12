# License: MIT
"""HERE's Geocoding and Search API v7: https://docs.here.com/geocoding-and-search/docs/code-geocode-address"""

from hub_erp.geolocation.service import AddressService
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

		items = (self.get_json(URL, params) or {}).get("items") or []
		if not items:
			return None

		item = items[0]
		address = item.get("address") or {}
		street = " ".join(part for part in (address.get("houseNumber"), address.get("street")) if part)
		position = item["position"]

		# HERE names the country with 3 letters (countryCode), so the cleaner finds it by its name.
		return Place(
			service="",
			id=item.get("id") or "",
			label=item.get("title") or address.get("label") or "",
			line1=street,
			city=address.get("city") or "",
			county=address.get("county") or "",
			state=address.get("stateCode") or address.get("state") or "",
			postcode=address.get("postalCode") or "",
			country=address.get("countryName") or "",
			country_code="",
			lat=float(position["lat"]),
			lng=float(position["lng"]),
		)
