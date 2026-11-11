# License: MIT
"""The point of a text, from the first address service that answers (registry.py), for an Address and for a typed Near."""

from hub_erp.geolocation import registry
from hub_erp.geolocation.service import GEOCODE
from hub_erp.geolocation.types.point import Point


def has_geocoder() -> bool:
	"""True when the Address services table has a service that geocodes."""
	return bool(registry.in_order(GEOCODE))


def geocode(text: str) -> Point | None:
	"""The point of `text`, or None when the service that answered found no match. Raises `ServiceError` when no
	service answers, so the caller tries again later."""
	_name, place = registry.ask_in_order(GEOCODE, lambda service: service.geocode(text))
	if not place or place.lat is None or place.lng is None:
		return None

	return Point(place.lat, place.lng)
