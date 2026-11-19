# License: MIT

from hub_erp.geolocation.types.here_address import HereAddress
from hub_erp.geolocation.types.here_position import HerePosition
from hub_erp.geolocation.types.service_answer import ServiceAnswer


class HereItem(ServiceAnswer):
	"""One item of HERE's Geocoding and Search API v7 (https://docs.here.com/geocoding-and-search/docs/code-geocode-address).
	A geocoded item always has a position, so one without is a bad answer."""

	id: str = ""
	title: str = ""
	address: HereAddress = HereAddress()
	position: HerePosition
