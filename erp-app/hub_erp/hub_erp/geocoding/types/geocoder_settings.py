# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class GeocoderSettings:
	"""What a provider is built with, from Frappe's Geolocation Settings: the key of Geoapify or HERE, the server of a
	self-hosted Nominatim, the language of the answers, and the User-Agent that names this site."""

	api_key: str
	base_url: str
	lang: str
	user_agent: str
