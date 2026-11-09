# License: MIT


class GeocodingError(Exception):
	"""The provider did not answer (no network, a refused key, too many calls). An address it cannot place is not an
	error: `geocode` gives None."""
