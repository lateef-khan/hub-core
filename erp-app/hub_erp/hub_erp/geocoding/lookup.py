# License: MIT
"""The point of a typed address or postal code (the Contractor Explorer's Near). Each text is asked once and kept in
Frappe's cache, so a dispatcher who searches again makes no new call."""

import frappe

from hub_erp.geocoding.settings import active_geocoder
from hub_erp.geocoding.types.point import Point

CACHE_PREFIX = "hub_erp_geocode_text"
FOUND_SECONDS = 30 * 24 * 3600
# A text with no match is asked again sooner, as a provider's data grows.
NOT_FOUND_SECONDS = 24 * 3600


def geocode_text(text: str) -> Point | None:
	"""The point of `text`, or None when there is no provider or no match."""
	text = " ".join((text or "").split())
	if not text:
		return None

	active = active_geocoder()
	if not active:
		return None

	provider, geocoder = active
	key = f"{CACHE_PREFIX}:{provider}:{text.lower()}"
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return Point(*cached) if cached else None

	point = geocoder.geocode(text)
	if point:
		frappe.cache.set_value(key, [point.lat, point.lng], expires_in_sec=FOUND_SECONDS)
	else:
		frappe.cache.set_value(key, [], expires_in_sec=NOT_FOUND_SECONDS)

	return point
