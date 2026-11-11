# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
	"""A place on the map, in degrees (WGS 84, as every provider and Leaflet use)."""

	lat: float
	lng: float
