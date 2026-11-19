# License: MIT

from hub_erp.geolocation.types.service_answer import ServiceAnswer


class GeoapifyResult(ServiceAnswer):
	"""One result of Geoapify's Address Autocomplete and forward geocoding (the "geocoding JSON object" of
	https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/)."""

	place_id: str = ""
	formatted: str = ""
	housenumber: str = ""
	street: str = ""
	city: str = ""
	county: str = ""
	state: str = ""
	state_code: str = ""
	postcode: str = ""
	country: str = ""
	country_code: str = ""
	lat: float | None = None
	lon: float | None = None
