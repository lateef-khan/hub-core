# License: MIT
"""The point of a text, from the first address service that answers (registry.py), for an Address and for a typed Near.

A call that fails in a way that often passes in a moment (a timeout, no network, a server error) is made once more after
RETRY_SECONDS, to the same service, before it counts as one failure of that service (outages.py). The shared session
(shared/http.py) already asks again on 429, 502, 503 and 504; this retry covers what it does not: a timeout, no network
and a 500."""

from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_fixed

from hub_erp.geolocation import registry
from hub_erp.geolocation.service import GEOCODE
from hub_erp.geolocation.types.point import Point
from hub_erp.geolocation.types.service_error import ServiceError

RETRY_SECONDS = 2


def has_geocoder() -> bool:
	"""True when the Address services table has a service that geocodes."""
	return bool(registry.in_order(GEOCODE))


def geocode(text: str) -> Point | None:
	"""The point of `text`, or None when the service that answered found no match. Raises `ServiceError` when no
	service answers, so the caller tries again later."""
	_name, place = registry.ask_in_order(GEOCODE, lambda service: once_more(service.geocode, text))
	if not place or place.lat is None or place.lng is None:
		return None

	return Point(place.lat, place.lng)


def once_more(call, *args):
	"""`call(*args)`, made a second time when the first fails in a way that often passes in a moment."""
	retrying = Retrying(
		retry=retry_if_exception(
			lambda error: isinstance(error, ServiceError) and bool(error.kind and error.kind.passes)
		),
		stop=stop_after_attempt(2),
		wait=wait_fixed(RETRY_SECONDS),
		reraise=True,
	)

	return retrying(call, *args)
