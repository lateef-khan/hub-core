# License: MIT
"""A Nominatim server's search: https://nominatim.org/release-docs/latest/api/Search/

Meant for a self-hosted server. The public one allows at most one call a second, no bulk geocoding and no autocomplete,
and it refuses a call without a User-Agent that names the caller (Python's default is refused with 403)."""

from hub_erp.geolocation.service import AddressService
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
		places = self.get_json(url, params, headers={"User-Agent": self.settings.user_agent})
		if not places:
			return None

		place = places[0]
		address = place.get("address") or {}
		street = " ".join(part for part in (address.get("house_number"), address.get("road")) if part)

		return Place(
			service="",
			id=str(place.get("place_id") or ""),
			label=place.get("display_name") or "",
			line1=street,
			city=address.get("city") or address.get("town") or address.get("village") or "",
			county=address.get("county") or "",
			state=address.get("state") or "",
			postcode=address.get("postcode") or "",
			country=address.get("country") or "",
			country_code=(address.get("country_code") or "").upper(),
			lat=float(place["lat"]),
			lng=float(place["lon"]),
		)
