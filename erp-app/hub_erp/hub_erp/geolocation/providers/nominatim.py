# License: MIT
"""A Nominatim server's search: https://nominatim.org/release-docs/latest/api/Search/

Meant for a self-hosted server. The public one allows at most one call a second, no bulk geocoding and no autocomplete,
and it refuses a call without a User-Agent that names the caller (Python's default is refused with 403)."""

from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.types.nominatim_place import NominatimPlace
from hub_erp.geolocation.types.place import Place


class Nominatim(AddressService):
	attribution = "© OpenStreetMap contributors"
	attribution_url = "https://www.openstreetmap.org/copyright"
	osm_data = True

	def geocode(self, text: str) -> Place | None:
		params = {"q": text, "format": "jsonv2", "limit": 1, "addressdetails": 1}
		if self.settings.lang:
			params["accept-language"] = self.settings.lang

		url = f"{self.settings.base_url.rstrip('/')}/search"
		places = self.get_json(
			url, params, headers={"User-Agent": self.settings.user_agent}, shape=list[NominatimPlace]
		)
		if not places:
			return None

		place = places[0]
		address = place.address
		street = " ".join(part for part in (address.house_number, address.road) if part)

		return Place(
			service="",
			id=place.place_id,
			label=place.display_name,
			line1=street,
			city=address.city or address.town or address.village,
			county=address.county,
			state=address.state,
			postcode=address.postcode,
			country=address.country,
			country_code=address.country_code.upper(),
			lat=place.lat,
			lng=place.lon,
		)
