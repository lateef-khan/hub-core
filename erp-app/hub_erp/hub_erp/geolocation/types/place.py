# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
	"""The one shape every address service gives, for a suggestion and for a geocoded text. `normalize.py` cleans it, so
	every service's answer reads the same.

	`id` is the service's own id of the place; `label` is its one-line text. A field the service does not give is blank.
	`lat` and `lng` are in degrees (WGS 84); None when the service gave no point."""

	service: str
	id: str
	label: str
	line1: str
	city: str
	county: str
	state: str
	postcode: str
	country: str
	country_code: str
	lat: float | None
	lng: float | None
