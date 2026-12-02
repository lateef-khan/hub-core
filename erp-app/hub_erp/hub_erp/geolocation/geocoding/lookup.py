# License: MIT
"""The point of a typed address or postal code (the Contractor Explorer's Near). Each text is asked once and kept in
the framework's cache, so a dispatcher who searches again makes no new call."""

import frappe

from hub_erp.geolocation.geocoding.geocoder import geocode, has_geocoder
from hub_erp.geolocation.types.point import Point

CACHE_PREFIX = "hub_erp_geocode_text"
FOUND_SECONDS = 30 * 24 * 3600
# A text with no match is asked again sooner, as a provider's data grows.
NOT_FOUND_SECONDS = 24 * 3600


def geocode_text(text: str) -> Point | None:
	"""The point of `text`, or None when there is no service or no match. Raises `ServiceError` when no service
	answers."""
	text = " ".join((text or "").split())
	if not text:
		return None

	if not has_geocoder():
		return None

	# A point is the same whichever service found it, so the key is the text alone.
	key = f"{CACHE_PREFIX}:{text.lower()}"
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return Point(*cached) if cached else None

	point = geocode(text)
	if point:
		frappe.cache.set_value(key, [point.lat, point.lng], expires_in_sec=FOUND_SECONDS)
	else:
		frappe.cache.set_value(key, [], expires_in_sec=NOT_FOUND_SECONDS)

	return point
