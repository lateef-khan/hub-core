# License: MIT

from dataclasses import dataclass

from hub_erp.geolocation.types.service_settings import ServiceSettings


@dataclass(frozen=True)
class GeolocationSettings:
	"""The framework's Geolocation Settings with Hub ERP's fields, read as plain values."""

	# The framework's own "Enable Address Autocompletion".
	autocomplete: bool
	geocode_addresses: bool
	# The Address services rows, in order: each one's name and settings. The first that answers is used.
	services: tuple[tuple[str, ServiceSettings], ...]
	# The services whose row has "Show Service Credit" off.
	hidden_credits: frozenset[str]
	# "km" or "mi".
	distance_unit: str
