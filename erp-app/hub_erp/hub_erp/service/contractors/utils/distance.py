# License: MIT
"""The straight-line (great-circle) distance between two points, by the haversine formula on a sphere of the mean Earth
radius. It is the distance a dispatcher compares contractors by, not the driving distance: no outside call is made."""

from math import asin, cos, radians, sin, sqrt

from hub_erp.geolocation.types.point import Point

EARTH_RADIUS_KM = 6371.0
KM_PER_MILE = 1.609344
MI = "mi"


def distance(a: Point, b: Point, unit: str) -> float:
	"""The distance from `a` to `b` in `unit`, "km" or "mi"."""
	lat_a, lat_b = radians(a.lat), radians(b.lat)
	half_lat = (lat_b - lat_a) / 2
	half_lng = radians(b.lng - a.lng) / 2
	km = 2 * EARTH_RADIUS_KM * asin(sqrt(sin(half_lat) ** 2 + cos(lat_a) * cos(lat_b) * sin(half_lng) ** 2))

	return km / KM_PER_MILE if unit == MI else km
