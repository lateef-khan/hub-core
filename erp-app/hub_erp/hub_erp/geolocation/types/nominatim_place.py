# License: MIT

from hub_erp.geolocation.types.osm_address import OsmAddress
from hub_erp.geolocation.types.service_answer import ServiceAnswer


class NominatimPlace(ServiceAnswer):
	"""One place of a Nominatim search with `format=jsonv2` (https://nominatim.org/release-docs/latest/api/Output/). It
	gives its point as text ("40.0016458"); a place with no point is a bad answer."""

	place_id: str = ""
	display_name: str = ""
	address: OsmAddress = OsmAddress()
	lat: float
	lon: float
