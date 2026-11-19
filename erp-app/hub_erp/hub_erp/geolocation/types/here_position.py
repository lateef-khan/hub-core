# License: MIT

from hub_erp.geolocation.types.service_answer import ServiceAnswer


class HerePosition(ServiceAnswer):
	"""The point of a HERE item, in degrees."""

	lat: float
	lng: float
