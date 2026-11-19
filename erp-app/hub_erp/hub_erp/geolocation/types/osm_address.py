# License: MIT

from hub_erp.geolocation.types.service_answer import ServiceAnswer


class OsmAddress(ServiceAnswer):
	"""The `address` of a Nominatim or LocationIQ place (`addressdetails=1`), in OpenStreetMap's names. A place in a town
	or a village names it in `town` or `village`, not `city`. `state_code` is LocationIQ's (`statecode=1`)."""

	house_number: str = ""
	road: str = ""
	city: str = ""
	town: str = ""
	village: str = ""
	county: str = ""
	state: str = ""
	state_code: str = ""
	postcode: str = ""
	country: str = ""
	country_code: str = ""
