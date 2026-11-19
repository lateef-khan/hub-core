# License: MIT

from hub_erp.geolocation.types.osm_address import OsmAddress
from hub_erp.geolocation.types.service_answer import ServiceAnswer


class LocationIQPlace(ServiceAnswer):
	"""One place of LocationIQ's autocomplete, search or lookup (https://docs.locationiq.com/reference/search). Its ids
	come as text or as numbers, and its point as text."""

	osm_type: str = ""
	osm_id: str = ""
	display_name: str = ""
	address: OsmAddress = OsmAddress()
	lat: float | None = None
	lon: float | None = None
